"""Fungsi pemformatan antarmuka, sanitasi error aman-XSS, dan panel observability (Milestone 5)."""

from __future__ import annotations

import html
import json
import re
from typing import Any

from src.citation_guard import CitationAuditResult, EvidenceRecord
from src.guardrails import sanitize_output


_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s'\",;<>()]+")
_POSIX_FILE_RE = re.compile(
    r"(?<![A-Za-z0-9:/])(?:/[A-Za-z0-9._-]+){2,}(?:\.(?:db|py|json|jsonl|sqlite3|env|csv|md|txt))?"
)
_FILE_URI_RE = re.compile(r"file:///[^\s'\",;<>()]+", re.IGNORECASE)

_TOOL_LABELS: dict[str, tuple[str, str]] = {
    "cari_dokumen_pengetahuan": ("RAG ChromaDB", "Pencarian regulasi & SOP semantik (M3)"),
    "cek_detail_lokasi": ("MCP Detail Lokasi", "Cek tarif, jam buka & fasilitas SQLite"),
    "cari_katalog_wisata": ("MCP Katalog Wisata", "Filter katalog per kabupaten/harga/UMKM"),
    "optimasi_paket_wisata": ("MCP Solver CSP (M2)", "Optimasi paket 4 kategori + UMKM"),
    "hitung_rute_optimal": ("MCP Rute A*/UCS (M1)", "Pencarian rute optimal ruang keadaan"),
}


def default_tool_states() -> dict[str, dict[str, Any]]:
    """State awal indikator seluruh alat agen untuk satu sesi pengguna."""
    return {
        name: {"state": "idle", "duration_ms": None}
        for name in _TOOL_LABELS
    }


def default_session_metrics() -> dict[str, Any]:
    """Akumulasi metrik sesi terisolasi untuk panel observability."""
    return {
        "turns": 0,
        "total_prompt_tokens": 0,
        "total_output_tokens": 0,
        "total_tokens": 0,
        "last_metrics": None,
    }


def sanitize_ui_error(message: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Samarkan kunci rahasia, PII, serta jalur berkas sistem lokal sebelum tampil di UI."""
    cleaned = sanitize_output(str(message or ""), extra_secrets=extra_secrets)
    cleaned = _FILE_URI_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = _WIN_PATH_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = _POSIX_FILE_RE.sub("[LOCAL_PATH]", cleaned)
    return cleaned.strip()


def format_enterprise_response(
    answer: str,
    trace_steps: list[str] | None = None,
    citations: list[str] | None = None,
) -> str:
    """Format jawaban dengan blok lipat <details> dan daftar rujukan (kontrak Praktikum P12)."""
    out = str(answer or "").strip()
    if trace_steps:
        langkah = "\n".join(f"- {step}" for step in trace_steps if str(step).strip())
        if langkah:
            out += (
                "\n\n<details>\n"
                "<summary><b>Jejak Penalaran Agen</b></summary>\n\n"
                f"{langkah}\n\n"
                "</details>"
            )
    if citations:
        sumber = "\n".join(f"- {cit}" for cit in citations if str(cit).strip())
        if sumber:
            out += f"\n\n### Sumber Rujukan\n{sumber}"
    return out


def format_inline_trace_lines(steps: list[Any]) -> list[str]:
    """Konversi daftar ReActStep menjadi ringkasan baris aman untuk blok <details>."""
    lines: list[str] = []
    for step in steps or []:
        action = getattr(step, "action", "")
        thought = sanitize_ui_error(getattr(step, "thought", ""))
        dur = float(getattr(step, "duration_ms", 0.0) or 0.0)
        status = "ERROR" if getattr(step, "is_error", False) else "OK"
        lines.append(
            f"Langkah {getattr(step, 'step_index', '?')} | `{action}` ({status}, {dur:.1f} ms): {thought}"
        )
    return lines


def compact_session_history(
    history: list[tuple[str, str]],
    *,
    max_turns: int = 6,
    max_words: int = 1200,
) -> list[tuple[str, str]]:
    """Padatkan riwayat percakapan berdasarkan anggaran kata sambil menjaga pasangan dialog utuh."""
    if not history:
        return []
    pairs: list[tuple[tuple[str, str], tuple[str, str]]] = []
    idx = 0
    while idx + 1 < len(history):
        u_role, u_txt = history[idx]
        a_role, a_txt = history[idx + 1]
        if u_role == "user" and a_role in {"assistant", "model"}:
            pairs.append(((u_role, str(u_txt)), (a_role, str(a_txt))))
            idx += 2
        else:
            idx += 1

    kept_pairs: list[tuple[tuple[str, str], tuple[str, str]]] = []
    used_words = 0
    for pair in reversed(pairs[-max_turns:]):
        pair_words = len(pair[0][1].split()) + len(pair[1][1].split())
        if kept_pairs and used_words + pair_words > max_words:
            break
        kept_pairs.append(pair)
        used_words += pair_words

    out: list[tuple[str, str]] = []
    for u_msg, a_msg in reversed(kept_pairs):
        out.append(u_msg)
        out.append(a_msg)
    return out


def render_thought_trace_md(steps: list[Any] | None) -> str:
    """Render daftar ReActStep menjadi Markdown jejak penalaran terstruktur & tersanitasi."""
    if not steps:
        return "_Belum ada jejak penalaran pada sesi ini. Kirim pertanyaan untuk memulai siklus ReAct._"

    blocks: list[str] = []
    for step in steps:
        idx = getattr(step, "step_index", "?")
        action = str(getattr(step, "action", "-"))
        is_err = bool(getattr(step, "is_error", False))
        dur = float(getattr(step, "duration_ms", 0.0) or 0.0)
        thought = sanitize_ui_error(str(getattr(step, "thought", "") or "-"))
        args = getattr(step, "action_input", {}) or {}
        obs_raw = str(getattr(step, "observation", "") or "")
        obs_clean = sanitize_ui_error(obs_raw)
        if len(obs_clean) > 420:
            obs_clean = obs_clean[:417] + "..."

        status_badge = "GALAT" if is_err else "OK"
        args_str = json.dumps(args, ensure_ascii=False, sort_keys=True)
        if len(args_str) > 260:
            args_str = args_str[:257] + "..."

        blocks.append(
            f"#### Langkah {idx} — `{action}` (`{status_badge}` · `{dur:.1f} ms`)\n"
            f"- **Thought:** {thought}\n"
            f"- **Argumen:** `{args_str}`\n"
            f"- **Observation:** {obs_clean}"
        )
    return "\n\n---\n\n".join(blocks)


def render_citations_html(
    citations: list[EvidenceRecord] | None,
    audit: CitationAuditResult | None = None,
) -> str:
    """Render panel kartu sitasi terverifikasi dengan html.escape() ketat mencegah XSS."""
    warnings_html = ""
    if audit is not None and (audit.has_phantom_citations or audit.warnings):
        phantom = ", ".join(html.escape(p) for p in audit.phantom_citations) or "-"
        warn_items = "".join(f"<li>{html.escape(w)}</li>" for w in audit.warnings)
        warnings_html = (
            "<div class='toba-cite-warning'>"
            f"<b>Audit Sitasi:</b> ID tidak terverifikasi dihapus (<code>{phantom}</code>) · "
            f"Presisi: <b>{audit.citation_precision:.2f}</b>"
            + (f"<ul>{warn_items}</ul>" if warn_items else "")
            + "</div>"
        )

    if not citations:
        empty_box = (
            "<div class='toba-empty-panel'>"
            "Tidak ada ID bukti dokumen atau catatan MCP yang disitasi pada jawaban terakhir."
            "</div>"
        )
        return warnings_html + empty_box

    cards: list[str] = []
    for rec in citations:
        cid = html.escape(str(rec.citation_id))
        label = html.escape(sanitize_ui_error(str(rec.label)))
        excerpt = html.escape(sanitize_ui_error(str(rec.excerpt)))
        if len(excerpt) > 240:
            excerpt = excerpt[:237] + "..."

        if rec.source_kind == "rag_document":
            kind_label = "Regulasi / SOP (RAG)"
            kind_cls = "toba-src-rag"
        elif rec.source_kind == "rag_dataset":
            kind_label = "Fakta Wisata (RAG)"
            kind_cls = "toba-src-rag"
        else:
            kind_label = "Alat Bisnis FastMCP"
            kind_cls = "toba-src-mcp"

        meta = rec.metadata or {}
        meta_bits: list[str] = []
        if meta.get("similarity") is not None:
            meta_bits.append(f"skor {float(meta['similarity']):.3f}")
        if meta.get("kategori"):
            meta_bits.append(html.escape(str(meta["kategori"])))
        if meta.get("source_sheet"):
            meta_bits.append(f"sheet {html.escape(str(meta['source_sheet']))}")
        meta_line = f" <span class='toba-cite-meta'>({' · '.join(meta_bits)})</span>" if meta_bits else ""

        cards.append(
            "<div class='toba-cite-card'>"
            "<div class='toba-cite-top'>"
            f"<code class='toba-cite-id'>[{cid}]</code>"
            f"<span class='toba-cite-kind {kind_cls}'>{kind_label}</span>"
            "</div>"
            f"<div class='toba-cite-label'>{label}{meta_line}</div>"
            f"<div class='toba-cite-excerpt'>{excerpt}</div>"
            "</div>"
        )

    precision_line = (
        f"<div class='toba-cite-summary'>Sitasi terverifikasi: <b>{len(citations)}</b> · "
        f"Presisi Audit: <b>{audit.citation_precision:.2f}</b></div>"
        if audit is not None
        else f"<div class='toba-cite-summary'>Sitasi terverifikasi: <b>{len(citations)}</b></div>"
    )
    return warnings_html + precision_line + "".join(cards)


def _state_badge_spec(state: str) -> tuple[str, str]:
    mapping = {
        "idle": ("Siap", "st-idle"),
        "running": ("Berjalan", "st-run"),
        "ok": ("Selesai", "st-ok"),
        "error": ("Galat", "st-err"),
        "waiting_confirmation": ("Menunggu HITL", "st-wait"),
        "cancelled": ("Dibatalkan", "st-cancel"),
    }
    return mapping.get(state, ("Siap", "st-idle"))


def render_mcp_status_html(
    tool_states: dict[str, dict[str, Any]] | None,
    system_health: dict[str, Any],
    operational_mode: str,
) -> str:
    """Render indikator konektivitas nyata Gemini/ChromaDB/SQLite dan status 5 alat agen."""
    states = tool_states or default_tool_states()
    gem = system_health.get("gemini") or {}
    rag = system_health.get("rag") or {}
    mcp = system_health.get("mcp") or {}

    is_offline = "RAG-Only" in operational_mode
    mode_cls = "mode-offline" if is_offline else "mode-online"
    mode_text = "Mode RAG-Only (Offline)" if is_offline else "Full Agent (Online)"

    gem_state = "Siap" if gem.get("status") in {"ready", "configured"} else "Kunci Kosong"
    gem_cls = "st-ok" if gem.get("status") in {"ready", "configured"} else "st-err"
    rag_state = f"{rag.get('chunk_count', 0)} chunk" if rag.get("status") == "ready" else "Belum Siap"
    rag_cls = "st-ok" if rag.get("status") == "ready" else "st-err"
    mcp_state = f"{len(mcp.get('tools') or [])} alat" if mcp.get("status") in {"ready", "standby"} else "Terputus"
    mcp_cls = "st-ok" if mcp.get("status") in {"ready", "standby"} else "st-err"

    rows: list[str] = []
    for tool_name, (short_label, desc) in _TOOL_LABELS.items():
        st = states.get(tool_name) or {}
        st_label, st_cls = _state_badge_spec(str(st.get("state") or "idle"))
        dur = st.get("duration_ms")
        dur_txt = f" · {float(dur):.1f} ms" if dur is not None else ""
        rows.append(
            "<div class='toba-tool-row'>"
            f"<div><div class='toba-tool-name'>{html.escape(short_label)}</div>"
            f"<div class='toba-tool-desc'>{html.escape(desc)}</div></div>"
            f"<span class='toba-st-pill {st_cls}'>{html.escape(st_label)}{dur_txt}</span>"
            "</div>"
        )

    return (
        "<div class='toba-status-box'>"
        f"<div class='toba-mode-banner {mode_cls}'>{html.escape(mode_text)}</div>"
        "<div class='toba-health-grid'>"
        f"<div class='toba-health-item'><span>Gemini ({html.escape(str(gem.get('model', '-')))})</span>"
        f"<b class='{gem_cls}'>{html.escape(gem_state)}</b></div>"
        f"<div class='toba-health-item'><span>ChromaDB RAG</span>"
        f"<b class='{rag_cls}'>{html.escape(rag_state)}</b></div>"
        f"<div class='toba-health-item'><span>FastMCP stdio</span>"
        f"<b class='{mcp_cls}'>{html.escape(mcp_state)}</b></div>"
        "</div>"
        "<div class='toba-tools-title'>Status Alat Agen & FastMCP</div>"
        + "".join(rows)
        + "</div>"
    )


def render_observability_html(
    session_metrics: dict[str, Any] | None,
    system_health: dict[str, Any],
) -> str:
    """Render panel observability berisi 10 metrik aktual tanpa angka karangan."""
    sm = session_metrics or default_session_metrics()
    last = sm.get("last_metrics")
    gem = system_health.get("gemini") or {}
    rag = system_health.get("rag") or {}
    mcp = system_health.get("mcp") or {}

    conn_summary = (
        f"LLM:{gem.get('status', '-')} · MCP:{mcp.get('status', '-')} · RAG:{rag.get('status', '-')}"
    )

    if not last:
        return (
            "<div class='toba-obs-box'>"
            "<div class='toba-tools-title'>Telemetri & Observability Aktual</div>"
            f"<div class='toba-obs-conn'>{html.escape(conn_summary)}</div>"
            "<div class='toba-empty-panel'>Menunggu eksekusi kueri pertama pada sesi ini.</div>"
            "</div>"
        )

    req_model = html.escape(str(last.get("requested_model") or "-"))
    act_model = html.escape(str(last.get("actual_model_version") or req_model))
    trace_id = html.escape(str(last.get("trace_id") or "-"))
    status = html.escape(str(last.get("status") or "-"))
    cite_status = html.escape(str(last.get("citation_status") or "-"))

    return (
        "<div class='toba-obs-box'>"
        "<div class='toba-tools-title'>Telemetri & Observability Aktual</div>"
        f"<div class='toba-obs-conn'>{html.escape(conn_summary)}</div>"
        "<div class='toba-obs-grid'>"
        f"<div><span>Model Gemini</span><b>{act_model}</b></div>"
        f"<div><span>Status / Trace ID</span><b>{status} · <code>{trace_id}</code></b></div>"
        f"<div><span>Token (In / Out / Total)</span><b>{last.get('input_tokens', 0)} / {last.get('output_tokens', 0)} / {last.get('total_tokens', 0)}</b></div>"
        f"<div><span>Akumulasi Token Sesi</span><b>{sm.get('total_tokens', 0)} ({sm.get('turns', 0)} giliran)</b></div>"
        f"<div><span>Total Response Time</span><b>{float(last.get('total_response_time_ms', 0.0)):.1f} ms</b></div>"
        f"<div><span>Time to First Event</span><b>{float(last.get('time_to_first_event_ms', 0.0)):.1f} ms</b></div>"
        f"<div><span>First Verified Response</span><b>{float(last.get('time_to_first_verified_response_ms', 0.0)):.1f} ms</b></div>"
        f"<div><span>Panggilan LLM / MCP / RAG</span><b>{last.get('llm_calls_count', 0)} / {last.get('mcp_tool_calls_count', 0)} / {last.get('rag_calls_count', 0)}</b></div>"
        f"<div><span>Langkah ReAct</span><b>{last.get('react_steps_count', 0)} langkah</b></div>"
        f"<div><span>Verifikasi Sitasi</span><b>{cite_status}</b></div>"
        "</div>"
        "</div>"
    )


def render_confirmation_card_md(planned_actions: list[dict[str, Any]]) -> str:
    """Format rencana pemanggilan alat solver/rute untuk kartu konfirmasi HITL."""
    lines = ["**Persetujuan Diperlukan (Mode Konfirmasi HITL)**", ""]
    for idx, act in enumerate(planned_actions, 1):
        tool_name = str(act.get("tool_name", "-"))
        summary = sanitize_ui_error(str(act.get("summary") or tool_name))
        thought = sanitize_ui_error(str(act.get("thought") or "-"))
        args_json = json.dumps(act.get("args") or {}, ensure_ascii=False)
        lines.append(
            f"{idx}. **`{tool_name}`** — {summary}\n"
            f"   - *Alasan agen:* {thought}\n"
            f"   - *Argumen:* `{args_json}`"
        )
    lines.append("")
    lines.append("Sesuaikan parameter di bawah (opsional), lalu pilih **Setujui & Jalankan** atau **Batal**.")
    return "\n".join(lines)
