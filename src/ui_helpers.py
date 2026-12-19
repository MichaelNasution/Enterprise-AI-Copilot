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
_INLINE_PM_RE = re.compile(r"\$\\pm\$|\\pm\b")
_RAW_CITE_RE = re.compile(r"\[([^\[\]]+)\]")

# Simbol LaTeX yang kerap ditulis model; delimiter inline "$" tidak diaktifkan di gr.Chatbot.
_LATEX_SYMBOLS: dict[str, str] = {
    "rightarrow": "→",
    "to": "→",
    "longrightarrow": "→",
    "leftarrow": "←",
    "leftrightarrow": "↔",
    "approx": "≈",
    "times": "×",
    "geq": "≥",
    "ge": "≥",
    "leq": "≤",
    "le": "≤",
    "neq": "≠",
    "cdot": "·",
    "pm": "±",
}
_LATEX_SYMBOL_RE = re.compile(
    r"\$?\\(" + "|".join(sorted(_LATEX_SYMBOLS, key=len, reverse=True)) + r")(?![A-Za-z])\$?"
)
_LATEX_PERCENT_RE = re.compile(r"\\%")

# Identitas teknis dari keluaran alat yang tidak ramah pengguna awam.
_JARGON_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"`?estimated_ferry_crossing`?"), "estimasi penyeberangan feri"),
    (re.compile(r"`?osrm_verified_road`?"), "jalan darat terverifikasi OSRM"),
    (re.compile(r"\s*\((?:Milestone|M)\s*\d+(?:\s*/\s*\d+)?\)"), ""),
    (re.compile(r"\b[Gg]raf simulasi internal\b"), "jaringan jalur Danau Toba"),
    (re.compile(r"\b[Gg]raf (?:rute )?(?:internal|jaringan Toba Copilot)\b"), "jaringan jalur Danau Toba"),
    (re.compile(r"\b[Gg]raf rute\b"), "jaringan jalur"),
    (re.compile(r"±\s?(?=\d[\d.,]*\s?(?:km|m|meter|menit|jam)\b)"), "sekitar "),
    (re.compile(r"(?<=[\s(])\s*(?:Catatan|Catatan penting):\s*"), "\n\nCatatan: "),
    (
        re.compile(r"Catatan:\s*Kemunculan regulasi.*?sewaktu-waktu\.", re.DOTALL),
        "Catatan: regulasi daerah dan tarif di data kami tidak membuktikan status pengelolaan "
        "maupun tarif hari ini; cek ulang ke pengelola sebelum berkunjung.",
    ),
    (
        re.compile(
            r"\b[Ss]napshot(?: dari)?(?: dataset| data)?(?: internal)?(?: pariwisata)?(?: Danau Toba)?\b"
        ),
        "data pariwisata kami",
    ),
)

_SOFT_WRAP_RE = re.compile(r"(?<=[^\s])[ \t]*\n(?=[A-Za-z(\"'])")
_DISCLAIMER_SENTENCE_PART_RE = r"(?:[^.!?\n]|\.(?=\d))*"
_DISCLAIMER_VARIANT_RE = re.compile(
    r"(?i)(?:catatan:\s*)?"
    + _DISCLAIMER_SENTENCE_PART_RE
    + r"(?:snapshot|data pariwisata kami|data internal|dataset internal)"
    + _DISCLAIMER_SENTENCE_PART_RE
    + r"(?:[.!?](?=\s|$)|$)"
)
_NUMERIC_TOKEN_RE = re.compile(r"\d(?:[\d.,]*\d)?")
_STANDARD_DISCLAIMER = (
    "Catatan: tarif dan status berasal dari data pariwisata kami, "
    "bukan data langsung pengelola, dan dapat berubah."
)


def join_soft_wraps(text: str) -> str:
    """Gabungkan baris baru liar di tengah kalimat; daftar, judul, tabel, dan paragraf baru tidak diubah."""
    return _SOFT_WRAP_RE.sub(" ", str(text or ""))


def clean_inline_latex(text: str) -> str:
    """Ubah simbol LaTeX inline (mis. $\\rightarrow$) menjadi karakter Unicode agar tidak tampil mentah."""
    cleaned = _LATEX_SYMBOL_RE.sub(lambda m: _LATEX_SYMBOLS[m.group(1)], str(text or ""))
    return _LATEX_PERCENT_RE.sub("%", cleaned)


def humanize_jargon(text: str) -> str:
    """Ganti identitas teknis internal dengan istilah yang mudah dipahami pengguna."""
    cleaned = str(text or "")
    for pattern, replacement in _JARGON_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def normalize_disclaimer(text: str) -> str:
    """Seragamkan catatan batas data hanya pada teks yang akan ditampilkan."""
    def _normalize(match: re.Match[str]) -> str:
        sentence = match.group(0)
        if _NUMERIC_TOKEN_RE.search(sentence):
            return f"{sentence.rstrip()}\n\n{_STANDARD_DISCLAIMER}"
        return _STANDARD_DISCLAIMER

    return _DISCLAIMER_VARIANT_RE.sub(_normalize, str(text or ""))


_CHIP_RE = re.compile(r"<a href='#toba-cite-(\d+)' class='toba-inline-cite'>\[\d+\]</a>|\[(\d+)\]")


def _thin_repeated_chips(text: str, min_repeats: int = 3) -> str:
    """Per paragraf, pertahankan chip sitasi pertama bila nomor yang sama berulang >= min_repeats kali."""
    paragraphs = re.split(r"(\n\s*\n)", text)
    for idx, block in enumerate(paragraphs):
        counts: dict[str, int] = {}
        for m in _CHIP_RE.finditer(block):
            counts[m.group(1) or m.group(2)] = counts.get(m.group(1) or m.group(2), 0) + 1
        repeated = {n for n, c in counts.items() if c >= min_repeats}
        if not repeated:
            continue
        seen: set[str] = set()

        def _keep(m: re.Match[str]) -> str:
            num = m.group(1) or m.group(2)
            if num not in repeated:
                return m.group(0)
            if num in seen:
                return ""
            seen.add(num)
            return m.group(0)

        paragraphs[idx] = _CHIP_RE.sub(_keep, block)
    return "".join(paragraphs)

_TOOL_LABELS: dict[str, tuple[str, str]] = {
    "cari_dokumen_pengetahuan": ("Pencarian Dokumen (RAG)", "Pencarian regulasi & SOP wisata"),
    "cek_detail_lokasi": ("Detail Lokasi", "Tarif, jam buka & fasilitas wisata"),
    "cari_katalog_wisata": ("Katalog Wisata", "Filter destinasi per kabupaten, harga & UMKM"),
    "optimasi_paket_wisata": ("Penyusun Paket (Solver)", "Optimasi paket 4 kategori & UMKM"),
    "hitung_rute_optimal": ("Pencari Rute (A*/UCS)", "Pencarian lintasan optimal antarlokasi"),
}

_FRIENDLY_ACTIVITY_LABELS: dict[str, str] = {
    "cari_dokumen_pengetahuan": "Mencari dokumen regulasi",
    "cek_detail_lokasi": "Memeriksa detail lokasi",
    "cari_katalog_wisata": "Mencari daftar destinasi dan UMKM",
    "optimasi_paket_wisata": "Menyusun paket wisata",
    "hitung_rute_optimal": "Menghitung rute terpendek",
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
    cleaned = str(message or "")
    cleaned = _FILE_URI_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = _WIN_PATH_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = _POSIX_FILE_RE.sub("[LOCAL_PATH]", cleaned)
    cleaned = sanitize_output(cleaned, extra_secrets=extra_secrets)
    return cleaned.strip()


def friendly_tool_label(tool_name: str, action_input: dict[str, Any] | None = None) -> str:
    """Kembalikan label bahasa alami yang mudah dipahami wisatawan untuk nama alat agen."""
    name = str(tool_name or "")
    if name == "hitung_rute_optimal":
        args = action_input or {}
        origin = str(args.get("titik_awal") or "").replace("_", " ").strip()
        destinations = args.get("daftar_tujuan") or []
        if isinstance(destinations, str):
            destinations = [destinations]
        destination = str(destinations[-1] if destinations else "").replace("_", " ").strip()
        if origin and destination:
            return f"Menghitung rute {origin} ke {destination}"
    return _FRIENDLY_ACTIVITY_LABELS.get(name, "Menjalankan alat bantu")


def build_follow_up_suggestions(steps: list[Any] | None) -> list[str]:
    """Bangun saran lanjutan lokal setelah langkah rute atau paket wisata."""
    valid_steps = list(steps or [])
    route_steps = [step for step in valid_steps if getattr(step, "action", "") == "hitung_rute_optimal"]
    if route_steps:
        args = getattr(route_steps[-1], "action_input", {}) or {}
        origin = str(args.get("titik_awal") or "").replace("_", " ").strip()
        raw_destinations = args.get("daftar_tujuan") or []
        destinations = raw_destinations
        if isinstance(destinations, str):
            destinations = [destinations]
        elif not isinstance(destinations, (list, tuple)):
            destinations = []
        destination = str(destinations[-1] if destinations else "").replace("_", " ").strip()
        suggestions = [
            f"Susun paket wisata di sekitar {destination}"
            if destination
            else "Susun paket wisata di sekitar destinasi ini"
        ]
        if origin and destination:
            suggestions.append(f"Hitung rute pulang dari {destination} ke {origin}")
    elif any(getattr(step, "action", "") == "optimasi_paket_wisata" for step in valid_steps):
        suggestions = [
            "Tampilkan paket paling hemat",
            "Prioritaskan kualitas",
            "Rute antar destinasi dalam paket",
        ]
    else:
        return []

    return [suggestion for suggestion in suggestions if len(suggestion) <= 60]


def format_streaming_answer(partial: str, citations: list[EvidenceRecord] | None = None) -> str:
    """Format teks parsial saat streaming: tutup tag sitasi yang terpotong dan ubah ke chip bernomor."""
    text = str(partial or "")
    last_open = text.rfind("[")
    if last_open != -1 and "]" not in text[last_open:]:
        text = text[:last_open].rstrip()
    return format_answer_for_display(text, citations, interactive_citations=True)


def format_answer_for_display(
    answer: str,
    citations: list[EvidenceRecord] | None = None,
    *,
    map_payload: dict[str, Any] | None = None,
    map_payloads: list[dict[str, Any]] | None = None,
    interactive_citations: bool = False,
) -> str:
    """Rapikan sitasi mentah [MCP:...]/[chunk_id] menjadi rujukan bernomor dan bersihkan LaTeX inline."""
    text = normalize_disclaimer(
        join_soft_wraps(
            humanize_jargon(
                clean_inline_latex(_INLINE_PM_RE.sub("±", str(answer or "").strip()))
            )
        )
    )
    if not text:
        return text

    num_map: dict[str, int] = {}
    ordered_recs: list[tuple[int, EvidenceRecord]] = []

    if citations:
        by_id = {rec.citation_id.strip(): rec for rec in citations if rec.citation_id.strip()}
        route_records = [
            rec for rec in citations if rec.metadata.get("tool") == "hitung_rute_optimal"
        ]
        if route_records:
            by_id["MCP:hitung_rute_optimal"] = route_records[-1]
        if by_id:
            def _replace_cite(match: re.Match[str]) -> str:
                raw_id = match.group(1).strip()
                rec = by_id.get(raw_id)
                if rec is None:
                    return match.group(0)
                if raw_id not in num_map:
                    num_map[raw_id] = len(ordered_recs) + 1
                    ordered_recs.append((num_map[raw_id], rec))
                num = num_map[raw_id]
                if interactive_citations:
                    return f"<a href='#toba-cite-{num}' class='toba-inline-cite'>[{num}]</a>"
                return f"[{num}]"

            text = _RAW_CITE_RE.sub(_replace_cite, text)
            if interactive_citations:
                text = re.sub(
                    r"(<a href='#toba-cite-(\d+)' class='toba-inline-cite'>\[\2\]</a>)"
                    r"(?:[ \t]*<a href='#toba-cite-\2' class='toba-inline-cite'>\[\2\]</a>)+",
                    r"\1",
                    text,
                )
            else:
                text = re.sub(r"(\[\d+\])(?:[ \t]*\1)+", r"\1", text)
            text = _thin_repeated_chips(text)

    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)

    blocks: list[str] = []
    route_payloads = [
        payload for payload in (map_payloads or []) if payload.get("kind") == "route"
    ]
    if map_payload and map_payload.get("kind") == "route" and map_payload not in route_payloads:
        route_payloads.append(map_payload)
    for route_idx, route_payload in enumerate(route_payloads, 1):
        lintasan = list(route_payload.get("lintasan") or [])
        if lintasan:
            chain = " · ".join(str(node).replace("_", " ").strip() for node in lintasan if str(node).strip())
        else:
            raw_chain = str(route_payload.get("lintasan_teks") or "")
            chain = raw_chain.replace("_", " ").replace("->", "·").replace("→", "·").strip()
        if chain:
            banner_label = "Rute utama:" if len(route_payloads) == 1 else f"Rute {route_idx}:"
            blocks.append(
                "<div class='toba-route-banner'>"
                f"<span class='toba-route-banner-label'>{banner_label}</span> "
                f"<strong class='toba-route-banner-chain'>{html.escape(chain)}</strong>"
                "</div>"
            )

    blocks.append(text)

    if ordered_recs:
        src_lines = [
            f"{num}. <span class='toba-mono-idx'>[{num}]</span> "
            f"{html.escape(sanitize_ui_error(rec.label))} (<code>{html.escape(rec.citation_id)}</code>)"
            for num, rec in ordered_recs
        ]
        blocks.append(
            "<details>\n"
            f"<summary><b>Sumber rujukan ({len(ordered_recs)})</b></summary>\n\n"
            + "\n".join(src_lines)
            + "\n\n</details>"
        )

    if map_payload:
        from src.map_viz import build_google_maps_url

        gmaps_url = build_google_maps_url(list(map_payload.get("coords") or []))
        links = ["<a href='#toba-open-map' class='toba-action-link'>Lihat di Peta</a>"]
        if gmaps_url:
            links.append(
                f"<a href='{html.escape(gmaps_url, quote=True)}' target='_blank' "
                "rel='noopener noreferrer' class='toba-action-link'>Buka Google Maps</a>"
            )
        blocks.append(f"<div class='toba-msg-actions'>{''.join(links)}</div>")

    return "\n\n".join(blocks)


def build_activity_message(
    steps: list[Any] | None,
    *,
    is_pending: bool = False,
    status_text: str = "",
    run_id: str = "run-trace",
) -> dict[str, Any] | None:
    """Bangun satu pesan metadata Gradio 6 sebagai accordion aktivitas agen di dalam chat."""
    valid_steps = [
        s
        for s in (steps or [])
        if getattr(s, "action", "") not in {"FINAL_ANSWER", "GUARDRAIL_BLOCK", "USER_CANCELLED"}
    ]
    if not valid_steps and not is_pending:
        return None

    lines: list[str] = []
    total_ms = 0.0
    for step in valid_steps:
        action = str(getattr(step, "action", "") or "proses")
        dur = float(getattr(step, "duration_ms", 0.0) or 0.0)
        total_ms += dur
        is_err = bool(getattr(step, "is_error", False))
        friendly = friendly_tool_label(action, getattr(step, "action_input", None))
        status_note = "gagal" if is_err else "selesai"
        duration_text = f"{dur / 1000.0:.1f}".replace(".", ",")
        lines.append(f"- {friendly} · {status_note} · {duration_text} dtk")

    if is_pending and status_text:
        pending_label = sanitize_ui_error(status_text).rstrip(".… ")
        if not lines:
            lines.append(f"- {pending_label or 'Memproses pertanyaan'} · berjalan")
        elif pending_label and not any(pending_label in line for line in lines):
            lines.append(f"- {pending_label} · berjalan")
        title = sanitize_ui_error(status_text)
    elif valid_steps:
        title = f"Aktivitas asisten ({len(valid_steps)} langkah)"
    else:
        title = "Memproses permintaan..."

    meta: dict[str, Any] = {
        "title": title,
        "id": run_id,
        "status": "pending" if is_pending else "done",
    }
    if not is_pending and total_ms > 0:
        meta["duration"] = round(total_ms / 1000.0, 2)

    return {
        "role": "assistant",
        "content": "\n".join(lines) if lines else "Menyiapkan langkah...",
        "metadata": meta,
    }


def render_header_status_badge(
    system_health: dict[str, Any],
    operational_mode: str,
) -> tuple[str, str]:
    """Ringkas status sistem nyata untuk satu chip status di header."""
    if "RAG-Only" in str(operational_mode or ""):
        return "Mode offline (RAG lokal)", "st-alert"
    gem = system_health.get("gemini") or {}
    rag = system_health.get("rag") or {}
    if gem.get("status") not in {"ready", "configured"}:
        return "API Gemini belum siap", "st-alert"
    if rag.get("status") != "ready":
        return "Basis pengetahuan belum siap", "st-alert"
    return "Sistem siap", "st-accent"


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
            f"#### Langkah {idx}: `{action}` (`{status_badge}` · `{dur:.1f} ms`)\n"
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
    for idx, rec in enumerate(citations, 1):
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
        score_badge = f"<span class='toba-cite-kind {kind_cls}'>{kind_label}</span>"
        if meta.get("similarity") is not None:
            sim_val = float(meta["similarity"])
            meta_bits.append(f"skor {sim_val:.3f}")
            score_badge = f"<span class='toba-cite-score'>Skor: {sim_val:.2f}</span>"
        if meta.get("kategori"):
            meta_bits.append(html.escape(str(meta["kategori"])))
        if meta.get("source_sheet"):
            meta_bits.append(f"sheet {html.escape(str(meta['source_sheet']))}")
        meta_line = f" <span class='toba-cite-meta'>({' · '.join(meta_bits)})</span>" if meta_bits else ""

        cards.append(
            f"<div id='source-card-{idx}' class='toba-cite-card'>"
            "<div class='toba-cite-top'>"
            f"<code class='toba-cite-id'>[{idx}] {cid}</code>"
            f"{score_badge}"
            "</div>"
            f"<div class='toba-cite-label'>{label}{meta_line}</div>"
            f"<div class='toba-cite-excerpt'>{excerpt}</div>"
            "</div>"
        )

    intro_line = (
        "<p class='toba-panel-intro'>Kutipan dokumen resmi dan katalog wisata yang mendasari jawaban asisten.</p>"
    )
    precision_line = (
        f"<div class='toba-cite-summary'>Sitasi terverifikasi: <b>{len(citations)}</b> · "
        f"Presisi Audit: <b>{audit.citation_precision:.2f}</b></div>"
        if audit is not None
        else f"<div class='toba-cite-summary'>Sitasi terverifikasi: <b>{len(citations)}</b></div>"
    )
    return warnings_html + intro_line + precision_line + "".join(cards)


def _state_badge_spec(state: str) -> tuple[str, str]:
    mapping = {
        "idle": ("Siap", "st-neutral"),
        "running": ("Berjalan", "st-accent"),
        "ok": ("Selesai", "st-accent"),
        "error": ("Galat", "st-alert"),
        "waiting_confirmation": ("Menunggu persetujuan", "st-alert"),
        "cancelled": ("Dibatalkan", "st-neutral"),
    }
    return mapping.get(state, ("Siap", "st-neutral"))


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
    gem_cls = "st-accent" if gem.get("status") in {"ready", "configured"} else "st-alert"
    rag_state = f"{rag.get('chunk_count', 0)} chunk" if rag.get("status") == "ready" else "Belum Siap"
    rag_cls = "st-accent" if rag.get("status") == "ready" else "st-alert"
    mcp_state = f"{len(mcp.get('tools') or [])} alat" if mcp.get("status") in {"ready", "standby"} else "Terputus"
    mcp_cls = "st-accent" if mcp.get("status") in {"ready", "standby"} else "st-alert"

    rows: list[str] = []
    chips: list[str] = []
    for tool_name, (short_label, desc) in _TOOL_LABELS.items():
        st = states.get(tool_name) or {}
        raw_st = str(st.get("state") or "idle")
        st_label, st_cls = _state_badge_spec(raw_st)
        dur = st.get("duration_ms")
        dur_txt = f" · {float(dur):.1f} ms" if dur is not None else ""
        rows.append(
            "<div class='toba-tool-row'>"
            f"<div><div class='toba-tool-name'>{html.escape(short_label)}</div>"
            f"<div class='toba-tool-desc'>{html.escape(desc)}</div></div>"
            f"<span class='toba-st-pill {st_cls}'>{html.escape(st_label)}{dur_txt}</span>"
            "</div>"
        )
        chip_cls = "toba-tool-chip is-active" if raw_st in {"running", "ok"} else "toba-tool-chip"
        chips.append(f"<code class='{chip_cls}'>{html.escape(tool_name)}</code>")

    return (
        "<div class='toba-status-box'>"
        f"<div class='toba-mode-banner {mode_cls}'>{html.escape(mode_text)}</div>"
        "<div class='toba-health-grid'>"
        f"<div class='toba-health-item'><span>Gemini ({html.escape(str(gem.get('model', '-')))})</span>"
        f"<b class='toba-st-pill {gem_cls}'>{html.escape(gem_state)}</b></div>"
        f"<div class='toba-health-item'><span>ChromaDB RAG</span>"
        f"<b class='toba-st-pill {rag_cls}'>{html.escape(rag_state)}</b></div>"
        f"<div class='toba-health-item'><span>FastMCP stdio</span>"
        f"<b class='toba-st-pill {mcp_cls}'>{html.escape(mcp_state)}</b></div>"
        "</div>"
        "<div class='toba-tools-title'>Status Alat Agen & FastMCP</div>"
        + "".join(rows)
        + f"<div class='toba-tool-chips'>{''.join(chips)}</div>"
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
        f"<div class='toba-obs-card toba-obs-wide'><span>Model Gemini</span><b class='toba-mono'>{act_model}</b></div>"
        f"<div class='toba-obs-card toba-obs-wide'><span>Status / Trace ID</span><b class='toba-mono'>{status} · <code>{trace_id}</code></b></div>"
        f"<div class='toba-obs-card'><span>Token (In / Out / Total)</span><b class='toba-mono'>{last.get('input_tokens', 0)} / {last.get('output_tokens', 0)} / {last.get('total_tokens', 0)}</b></div>"
        f"<div class='toba-obs-card'><span>Akumulasi Token Sesi</span><b class='toba-mono'>{sm.get('total_tokens', 0)} ({sm.get('turns', 0)} giliran)</b></div>"
        f"<div class='toba-obs-card'><span>Total Response Time</span><b class='toba-mono'>{float(last.get('total_response_time_ms', 0.0)):.1f} ms</b></div>"
        f"<div class='toba-obs-card'><span>Time to First Event</span><b class='toba-mono'>{float(last.get('time_to_first_event_ms', 0.0)):.1f} ms</b></div>"
        f"<div class='toba-obs-card'><span>First Verified Response</span><b class='toba-mono'>{float(last.get('time_to_first_verified_response_ms', 0.0)):.1f} ms</b></div>"
        f"<div class='toba-obs-card'><span>Panggilan LLM / MCP / RAG</span><b class='toba-mono'>{last.get('llm_calls_count', 0)} / {last.get('mcp_tool_calls_count', 0)} / {last.get('rag_calls_count', 0)}</b></div>"
        f"<div class='toba-obs-card'><span>Langkah ReAct</span><b class='toba-mono'>{last.get('react_steps_count', 0)} langkah</b></div>"
        f"<div class='toba-obs-card'><span>Verifikasi Sitasi</span><b>{cite_status}</b></div>"
        "</div>"
        "</div>"
    )


def render_confirmation_card_md(planned_actions: list[dict[str, Any]]) -> str:
    """Format rencana pemanggilan alat solver/rute secara ramah pengguna dengan rincian teknis terlipat."""
    lines = ["**Persetujuan Diperlukan**", ""]
    tech_entries: list[dict[str, Any]] = []
    for idx, act in enumerate(planned_actions, 1):
        tool_name = str(act.get("tool_name", "-"))
        args = act.get("args") or {}
        summary = sanitize_ui_error(str(act.get("summary") or friendly_tool_label(tool_name)))
        thought = sanitize_ui_error(str(act.get("thought") or "-"))

        if tool_name == "hitung_rute_optimal":
            origin = str(args.get("titik_awal") or "-").replace("_", " ")
            dests = [str(d).replace("_", " ") for d in (args.get("daftar_tujuan") or [])]
            chain = " · ".join([origin, *dests]) if dests else origin
            limit_km = args.get("batas_jarak_km", 250.0)
            lines.append(
                f"{idx}. Saya akan menghitung rute perjalanan **{chain}** dengan batas jarak {limit_km} km."
            )
        elif tool_name == "optimasi_paket_wisata":
            budget = args.get("anggaran_rupiah")
            budget_txt = f"Rp{int(budget):,}".replace(",", ".") if budget is not None else "sesuai preferensi"
            kab = str(args.get("kabupaten") or "Danau Toba")
            lines.append(
                f"{idx}. Saya akan menyusun paket wisata di **{kab}** dengan anggaran **{budget_txt}**."
            )
        else:
            lines.append(f"{idx}. {summary}")

        tech_entries.append({"tool": tool_name, "reason": thought, "args": args})

    lines.append("")
    lines.append("Sesuaikan parameter di bawah bila perlu, lalu pilih **Setujui & Jalankan** atau **Batal**.")
    if tech_entries:
        payload_json = json.dumps(tech_entries[0] if len(tech_entries) == 1 else tech_entries, ensure_ascii=False, indent=2)
        lines.extend(
            [
                "",
                "<details>",
                "<summary>Rincian teknis parameter (JSON)</summary>",
                "",
                f"```json\n{payload_json}\n```",
                "",
                "</details>",
            ]
        )
    return "\n".join(lines)
