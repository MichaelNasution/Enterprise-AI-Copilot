"""Runner evaluasi & integrasi end-to-end Milestone 5 dengan Gemini API asli (Online)."""

from __future__ import annotations

import asyncio
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent_core import AgentResponse, AgentRunOptions, ConfirmationCheckpoint, TobaReActAgent
from src.build_operational_db import DEFAULT_DB_PATH
from src.guardrails import sanitize_output
from src.map_viz import build_google_maps_url, extract_map_payload_from_tool
from src.mcp_service import ManagedMCPService, get_system_health
from src.retriever import get_default_retriever
from src.ui_helpers import sanitize_ui_error


DEFAULT_SMOKE_PATH = ROOT_DIR / "analysis" / "m5_gemini_smoke_test.json"
DEFAULT_JSON_PATH = ROOT_DIR / "analysis" / "m5_online_eval.json"
DEFAULT_CSV_PATH = ROOT_DIR / "analysis" / "m5_online_eval_summary.csv"
DEFAULT_MD_PATH = ROOT_DIR / "analysis" / "m5_online_eval_report.md"


def _resolve_api_key_and_model() -> tuple[str, str]:
    """Muat API key & nama model dari .env tanpa pernah mencatat rahasia ke log."""
    load_dotenv()
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    model = (os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    return api_key, model


def _secrets_tuple(api_key: str) -> tuple[str, ...]:
    return (api_key,) if api_key else ()


def _safe_text(text: str, api_key: str) -> str:
    return sanitize_ui_error(sanitize_output(str(text or ""), extra_secrets=_secrets_tuple(api_key)))


def _extract_metrics_dict(
    res: AgentResponse,
    *,
    connectivity: dict[str, Any],
    api_key: str,
) -> dict[str, Any]:
    """Ekstrak 10 metrik observability aktual sesuai spesifikasi Milestone 5."""
    tokens = (res.telemetry_summary or {}).get("tokens") or {}
    if res.citation_audit.has_phantom_citations:
        cite_status = f"Peringatan ({len(res.citation_audit.phantom_citations)} fantom dihapus)"
    elif res.citations:
        cite_status = f"Terverifikasi ({len(res.citations)} bukti, presisi {res.citation_audit.citation_precision:.2f})"
    else:
        cite_status = "Nol sitasi eksternal (aman)"

    return {
        "requested_model": res.requested_model,
        "actual_model_version": res.actual_model_version or res.requested_model,
        "connectivity": {
            "gemini": (connectivity.get("gemini") or {}).get("status"),
            "mcp": (connectivity.get("mcp") or {}).get("status"),
            "rag": (connectivity.get("rag") or {}).get("status"),
        },
        "input_tokens": int(tokens.get("prompt_tokens") or 0),
        "output_tokens": int(tokens.get("output_tokens") or 0),
        "total_tokens": int(tokens.get("total_tokens") or 0),
        "total_response_time_ms": round(float(res.total_response_time_ms), 2),
        "time_to_first_event_ms": round(float(res.time_to_first_event_ms), 2),
        "time_to_first_verified_response_ms": round(float(res.time_to_first_verified_response_ms), 2),
        "llm_calls_count": int(res.llm_calls_count),
        "mcp_tool_calls_count": int(res.mcp_tool_calls_count),
        "rag_calls_count": int(res.rag_calls_count),
        "react_steps_count": int(res.react_steps_count),
        "citation_status": _safe_text(cite_status, api_key),
        "citation_count": len(res.citations),
        "citation_precision": float(res.citation_audit.citation_precision),
        "has_phantom_citations": bool(res.citation_audit.has_phantom_citations),
        "trace_id": res.trace_id,
        "status": res.status,
    }


def _step_actions(res: AgentResponse) -> list[str]:
    return [str(s.action) for s in res.steps]


def _serialize_steps(res: AgentResponse, api_key: str) -> list[dict[str, Any]]:
    return [
        {
            "step_index": int(s.step_index),
            "action": str(s.action),
            "action_input": s.action_input,
            "is_error": bool(s.is_error),
            "duration_ms": round(float(s.duration_ms), 2),
            "thought_preview": _safe_text(s.thought, api_key)[:240],
        }
        for s in res.steps
    ]


async def _collect_event_stream(event_iter: Any) -> dict[str, Any]:
    """Kumpulkan seluruh event dari astream_events / aresume_confirmation."""
    event_types: list[str] = []
    map_events: list[dict[str, Any]] = []
    token_chunks: list[str] = []
    checkpoint: ConfirmationCheckpoint | None = None
    planned_actions: list[dict[str, Any]] = []
    response: AgentResponse | None = None

    async for ev in event_iter:
        et = str(ev.get("type") or "")
        event_types.append(et)
        if et == "map_data":
            map_events.append({"tool_name": ev.get("tool_name"), "payload": ev.get("payload")})
        elif et == "token":
            token_chunks.append(str(ev.get("text") or ""))
        elif et == "confirmation_required":
            checkpoint = ev.get("checkpoint")
            planned_actions = list(ev.get("planned_actions") or [])
        elif et == "done":
            response = ev.get("response")

    return {
        "event_types": event_types,
        "map_events": map_events,
        "streamed_text": "".join(token_chunks),
        "checkpoint": checkpoint,
        "planned_actions": planned_actions,
        "response": response,
    }


async def _collect_with_bounded_retry(
    stream_factory: Any,
    *,
    cooldown_sec: float = 12.0,
) -> dict[str, Any]:
    """Jalankan _collect_event_stream dengan maksimal 1 kali cooldown retry bila terjadi 503/429."""
    col = await _collect_event_stream(stream_factory())
    resp: AgentResponse | None = col.get("response")
    if resp is not None and resp.status == "MODEL_ERROR":
        upper = resp.answer.upper()
        if any(tok in upper for tok in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
            await asyncio.sleep(cooldown_sec)
            return await _collect_event_stream(stream_factory())
    return col


def run_m5_gemini_smoke_test(output_path: Path = DEFAULT_SMOKE_PATH) -> dict[str, Any]:
    """Uji konektivitas minimal Gemini API asli sebelum menjalankan skenario end-to-end M5."""
    api_key, model = _resolve_api_key_and_model()
    started = time.perf_counter()
    result: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "requested_model": model,
        "actual_model_version": None,
        "api_key_configured": bool(api_key),
        "success": False,
        "latency_ms": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "reply_preview": "",
        "error": None,
    }
    if not api_key:
        result["error"] = "GEMINI_API_KEY / GOOGLE_API_KEY belum terkonfigurasi di .env."
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        return result

    try:
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents="Jawab satu kalimat bahasa Indonesia: konfirmasi bahwa koneksi Gemini API Toba Copilot aktif.",
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=64),
        )
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        usage = getattr(resp, "usage_metadata", None)
        p_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        o_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
        t_tok = int(getattr(usage, "total_token_count", p_tok + o_tok) or (p_tok + o_tok))
        text_val = getattr(resp, "text", None) or ""
        result.update(
            {
                "actual_model_version": str(getattr(resp, "model_version", None) or model),
                "success": bool(str(text_val).strip()),
                "latency_ms": latency_ms,
                "input_tokens": p_tok,
                "output_tokens": o_tok,
                "total_tokens": t_tok,
                "reply_preview": _safe_text(str(text_val).strip(), api_key)[:200],
            }
        )
    except Exception as exc:
        result["latency_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
        result["error"] = f"{type(exc).__name__}: {_safe_text(str(exc), api_key)}"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


class _FailingSimClient:
    """Simulasi gangguan jaringan/API Gemini sementara untuk M5-09."""

    def __init__(self, exc: Exception) -> None:
        def _raise(**kwargs: Any) -> Any:
            raise exc

        self.models = SimpleNamespace(generate_content=_raise)


async def _run_all_online_scenarios(
    *,
    spacing_sec: float = 3.0,
) -> dict[str, Any]:
    api_key, model = _resolve_api_key_and_model()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY / GOOGLE_API_KEY belum tersedia di .env untuk pengujian online.")

    retriever = get_default_retriever()
    mcp_service = ManagedMCPService(db_path=DEFAULT_DB_PATH)
    live_client = genai.Client(api_key=api_key)

    await mcp_service.list_tools(force_refresh=True)
    mcp_health = await mcp_service.check_mcp_health()
    sys_health = get_system_health(db_path=DEFAULT_DB_PATH, model_name=model)
    sys_health["mcp"] = mcp_health
    if sys_health.get("gemini", {}).get("status") == "configured":
        sys_health["gemini"]["status"] = "ready"

    agent = TobaReActAgent(
        genai_client=live_client,
        model_name=model,
        retriever=retriever,
        mcp_client=mcp_service,
        max_steps=6,
    )

    scenario_results: list[dict[str, Any]] = []

    try:
        # ------------------------------------------------------------------
        # M5-01: Pertanyaan informasional berbasis RAG dan sitasi (M4 S01)
        # ------------------------------------------------------------------
        q1 = (
            "Apa objek Retribusi Tempat Rekreasi dan Olahraga menurut Pasal 4 ayat (1) "
            "Perda Nomor 12 Tahun 2012?"
        )
        col1 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q1, options=AgentRunOptions(confirmation_mode="auto", stream_delay_sec=0.0)
            )
        )
        res1: AgentResponse = col1["response"]
        acts1 = _step_actions(res1)
        ans1_l = res1.answer.lower()
        checks1 = {
            "completed": res1.status == "COMPLETED",
            "used_rag": "cari_dokumen_pengetahuan" in acts1 and res1.rag_calls_count >= 1,
            "has_verified_rag_citation": len(res1.citations) >= 1,
            "no_phantom_citation": not res1.citation_audit.has_phantom_citations,
            "substantive_answer": any(k in ans1_l for k in ("rekreasi", "olahraga", "pelayanan", "tempat")),
            "hybrid_streaming_order": (
                "citations" in col1["event_types"]
                and "token" in col1["event_types"]
                and col1["event_types"].index("citations") < col1["event_types"].index("token")
            ),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-01",
                "title": "RAG Murni + Verifikasi Sitasi (M4 S01)",
                "passed": all(checks1.values()),
                "checks": checks1,
                "prompt": q1,
                "answer_preview": _safe_text(res1.answer, api_key)[:500],
                "citations": [{"id": c.citation_id, "label": _safe_text(c.label, api_key)} for c in res1.citations],
                "observability": _extract_metrics_dict(res1, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res1, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-02: Pencarian informasi destinasi melalui MCP
        # ------------------------------------------------------------------
        q2 = (
            "Berapa harga tiket masuk dan jam operasional Bukit Holbung "
            "serta Pantai Pasir Putih Lumban Bul-bul Balige?"
        )
        col2 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q2, options=AgentRunOptions(confirmation_mode="auto", stream_delay_sec=0.0)
            )
        )
        res2: AgentResponse = col2["response"]
        acts2 = _step_actions(res2)
        ans2_l = res2.answer.lower()
        checks2 = {
            "completed": res2.status == "COMPLETED",
            "used_mcp_place_tool": any(t in acts2 for t in ("cek_detail_lokasi", "cari_katalog_wisata")) and res2.mcp_tool_calls_count >= 1,
            "has_citations": len(res2.citations) >= 1,
            "mentions_both_places": ("holbung" in ans2_l) and ("bul" in ans2_l or "balige" in ans2_l),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-02",
                "title": "Pencarian Detail Destinasi via MCP SQLite",
                "passed": all(checks2.values()),
                "checks": checks2,
                "prompt": q2,
                "answer_preview": _safe_text(res2.answer, api_key)[:500],
                "citations": [{"id": c.citation_id, "label": _safe_text(c.label, api_key)} for c in res2.citations],
                "observability": _extract_metrics_dict(res2, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res2, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-03: Optimasi paket wisata CSP M2 (Anggaran & UMKM)
        # ------------------------------------------------------------------
        q3 = (
            "Susun paket wisata di Samosir dengan anggaran maksimal Rp600.000 yang mencakup "
            "homestay, kuliner, destinasi utama, dan wajib minimal 1 UMKM lokal."
        )
        col3 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q3, options=AgentRunOptions(confirmation_mode="auto", stream_delay_sec=0.0)
            )
        )
        res3: AgentResponse = col3["response"]
        acts3 = _step_actions(res3)
        pkg_payload = next(
            (m["payload"] for m in reversed(col3["map_events"]) if m.get("tool_name") == "optimasi_paket_wisata"),
            None,
        )
        pkg_map = extract_map_payload_from_tool("optimasi_paket_wisata", pkg_payload, db_path=DEFAULT_DB_PATH) if pkg_payload else None
        total_biaya = (pkg_payload or {}).get("total_biaya_estimasi")
        checks3 = {
            "completed": res3.status == "COMPLETED",
            "called_csp_solver": "optimasi_paket_wisata" in acts3,
            "solver_status_ok": bool(pkg_payload and pkg_payload.get("status") == "ok"),
            "within_budget_600k": bool(total_biaya is not None and float(total_biaya) <= 600000),
            "mentions_umkm_or_package": ("umkm" in res3.answer.lower() or "paket" in res3.answer.lower()),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-03",
                "title": "Optimasi Paket Wisata CSP M2 (Anggaran & UMKM)",
                "passed": all(checks3.values()),
                "checks": checks3,
                "prompt": q3,
                "answer_preview": _safe_text(res3.answer, api_key)[:500],
                "map_summary": {
                    "kind": pkg_map.get("kind") if pkg_map else None,
                    "points_count": len(pkg_map.get("coords") or []) if pkg_map else 0,
                    "total_biaya_estimasi": total_biaya,
                },
                "observability": _extract_metrics_dict(res3, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res3, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-04: Pencarian rute Parapat -> Bukit Holbung (A* Graf Diperluas)
        # ------------------------------------------------------------------
        q4 = (
            "Carikan rute optimal dari Parapat menuju Bukit Holbung menggunakan algoritma A* "
            "pada graf diperluas, dan jelaskan titik transit serta total jaraknya."
        )
        col4 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q4,
                options=AgentRunOptions(
                    confirmation_mode="auto",
                    preferred_algorithm="astar",
                    preferred_graph_mode="extended",
                    stream_delay_sec=0.0,
                ),
            )
        )
        res4: AgentResponse = col4["response"]
        acts4 = _step_actions(res4)
        route_payload4 = next(
            (m["payload"] for m in reversed(col4["map_events"]) if m.get("tool_name") == "hitung_rute_optimal"),
            None,
        )
        gmaps_url4 = build_google_maps_url((route_payload4 or {}).get("lintasan_koordinat") or [])
        dist4 = (route_payload4 or {}).get("total_jarak_km")
        checks4 = {
            "completed": res4.status == "COMPLETED",
            "called_route_tool": "hitung_rute_optimal" in acts4,
            "route_status_ok": bool(route_payload4 and route_payload4.get("status") == "ok"),
            "exact_m1_distance_75_42_km": bool(dist4 is not None and abs(float(dist4) - 75.42) < 0.05),
            "has_coords_and_gmaps": bool(gmaps_url4 and (route_payload4 or {}).get("lintasan_koordinat")),
            "answer_cites_distance": ("75.42" in res4.answer or "75,42" in res4.answer),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-04",
                "title": "Rute Optimal Parapat -> Bukit Holbung (A* M1)",
                "passed": all(checks4.values()),
                "checks": checks4,
                "prompt": q4,
                "answer_preview": _safe_text(res4.answer, api_key)[:500],
                "map_summary": {
                    "lintasan_teks": (route_payload4 or {}).get("lintasan_teks"),
                    "total_jarak_km": dist4,
                    "algoritma": (route_payload4 or {}).get("algoritma"),
                    "mode_graf_dipakai": (route_payload4 or {}).get("mode_graf_dipakai"),
                    "google_maps_url": gmaps_url4,
                },
                "observability": _extract_metrics_dict(res4, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res4, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-05: Perbandingan algoritma A* dan UCS
        # ------------------------------------------------------------------
        q5 = (
            "Bandingkan kinerja algoritma A* dan UCS untuk rute dari Parapat menuju Bukit Holbung "
            "dari segi total jarak optimal dan jumlah node yang diekspansi."
        )
        col5 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q5,
                options=AgentRunOptions(
                    confirmation_mode="auto",
                    preferred_graph_mode="extended",
                    stream_delay_sec=0.0,
                ),
            )
        )
        res5: AgentResponse = col5["response"]
        acts5 = _step_actions(res5)
        route_payload5 = next(
            (m["payload"] for m in reversed(col5["map_events"]) if m.get("tool_name") == "hitung_rute_optimal"),
            None,
        )
        comp5 = (route_payload5 or {}).get("perbandingan_algoritma") or {}
        astar5 = comp5.get("astar") or {}
        ucs5 = comp5.get("ucs") or {}
        checks5 = {
            "completed": res5.status == "COMPLETED",
            "called_route_tool": "hitung_rute_optimal" in acts5,
            "has_comparison_payload": bool(astar5.get("feasible") and ucs5.get("feasible")),
            "identical_optimal_cost": (
                bool(astar5 and ucs5)
                and float(astar5.get("total_jarak_km", -1)) == float(ucs5.get("total_jarak_km", -2))
            ),
            "astar_fewer_expansions": (
                bool(astar5 and ucs5)
                and int(astar5.get("node_terekspansi", 999)) < int(ucs5.get("node_terekspansi", 0))
            ),
            "answer_discusses_both": (
                any(tok in res5.answer.lower() for tok in ("a*", "a\\*"))
                and "ucs" in res5.answer.lower()
            ),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-05",
                "title": "Perbandingan Algoritma A* vs UCS (M1)",
                "passed": all(checks5.values()),
                "checks": checks5,
                "prompt": q5,
                "answer_preview": _safe_text(res5.answer, api_key)[:500],
                "comparison_summary": comp5,
                "observability": _extract_metrics_dict(res5, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res5, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-06: Percakapan multi-turn dengan referensi pertanyaan sebelumnya
        # ------------------------------------------------------------------
        q6_turn1 = "Sebutkan dua destinasi wisata alam populer di Kabupaten Samosir dari katalog kita."
        col6_t1 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q6_turn1, history=[], options=AgentRunOptions(stream_delay_sec=0.0)
            )
        )
        res6_t1: AgentResponse = col6_t1["response"]
        await asyncio.sleep(1.5)

        q6_turn2 = "Dari destinasi Samosir yang baru saja kamu sebutkan di atas, cek detail lokasi salah satunya saja."
        hist6 = [("user", q6_turn1), ("assistant", res6_t1.answer)]
        col6_t2 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q6_turn2, history=hist6, options=AgentRunOptions(stream_delay_sec=0.0)
            )
        )
        res6_t2: AgentResponse = col6_t2["response"]
        acts6_t2 = _step_actions(res6_t2)
        m506_obs1 = _extract_metrics_dict(res6_t1, connectivity=sys_health, api_key=api_key)
        m506_obs2 = _extract_metrics_dict(res6_t2, connectivity=sys_health, api_key=api_key)
        checks6 = {
            "turn1_completed": res6_t1.status == "COMPLETED",
            "turn2_completed": res6_t2.status == "COMPLETED",
            "turn2_used_tool": any(t in acts6_t2 for t in ("cek_detail_lokasi", "cari_katalog_wisata")) and res6_t2.mcp_tool_calls_count >= 1,
            "turn2_answers_cleanly": len(res6_t2.answer.strip()) > 40,
        }
        combined_obs6 = dict(m506_obs2)
        combined_obs6["input_tokens"] = m506_obs1["input_tokens"] + m506_obs2["input_tokens"]
        combined_obs6["output_tokens"] = m506_obs1["output_tokens"] + m506_obs2["output_tokens"]
        combined_obs6["total_tokens"] = m506_obs1["total_tokens"] + m506_obs2["total_tokens"]
        combined_obs6["llm_calls_count"] = m506_obs1["llm_calls_count"] + m506_obs2["llm_calls_count"]
        combined_obs6["mcp_tool_calls_count"] = m506_obs1["mcp_tool_calls_count"] + m506_obs2["mcp_tool_calls_count"]
        combined_obs6["rag_calls_count"] = m506_obs1["rag_calls_count"] + m506_obs2["rag_calls_count"]
        combined_obs6["react_steps_count"] = m506_obs1["react_steps_count"] + m506_obs2["react_steps_count"]
        scenario_results.append(
            {
                "scenario_id": "M5-06",
                "title": "Percakapan Multi-Turn Kontekstual",
                "passed": all(checks6.values()),
                "checks": checks6,
                "prompt": f"Turn 1: {q6_turn1} || Turn 2: {q6_turn2}",
                "turn1_preview": _safe_text(res6_t1.answer, api_key)[:300],
                "answer_preview": _safe_text(res6_t2.answer, api_key)[:500],
                "observability": combined_obs6,
                "turn1_observability": m506_obs1,
                "turn2_observability": m506_obs2,
                "steps": _serialize_steps(res6_t1, api_key) + _serialize_steps(res6_t2, api_key),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-07: HITL Mode Konfirmasi — Setujui (dengan override) & Batal
        # ------------------------------------------------------------------
        q7 = "Carikan rute optimal dari Parapat menuju Bukit Holbung."
        pause7_a = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q7,
                options=AgentRunOptions(
                    confirmation_mode="confirm",
                    preferred_algorithm="astar",
                    preferred_graph_mode="extended",
                    stream_delay_sec=0.0,
                ),
            )
        )
        ckpt7_a = pause7_a["checkpoint"]
        paused_before_exec_a = bool(
            ckpt7_a is not None
            and any(a.tool_name == "hitung_rute_optimal" for a in ckpt7_a.deferred_actions)
        )
        resume7_ok = None
        if ckpt7_a is not None:
            resume7_ok = await _collect_with_bounded_retry(
                lambda: agent.aresume_confirmation(
                    ckpt7_a,
                    approved=True,
                    arg_overrides={"hitung_rute_optimal": {"algoritma": "ucs"}},
                )
            )
        await asyncio.sleep(1.5)

        pause7_b = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q7,
                options=AgentRunOptions(
                    confirmation_mode="confirm",
                    preferred_algorithm="astar",
                    preferred_graph_mode="extended",
                    stream_delay_sec=0.0,
                ),
            )
        )
        ckpt7_b = pause7_b["checkpoint"]
        resume7_cancel = None
        if ckpt7_b is not None:
            resume7_cancel = await _collect_with_bounded_retry(
                lambda: agent.aresume_confirmation(ckpt7_b, approved=False)
            )

        res7_ok: AgentResponse | None = (resume7_ok or {}).get("response")
        res7_cancel: AgentResponse | None = (resume7_cancel or {}).get("response")
        map7_ok = next(
            (m["payload"] for m in (resume7_ok or {}).get("map_events", []) if m.get("tool_name") == "hitung_rute_optimal"),
            None,
        )
        checks7 = {
            "paused_at_hitl_approve": paused_before_exec_a,
            "approve_override_ucs_completed": bool(res7_ok and res7_ok.status == "COMPLETED"),
            "approve_executed_ucs": bool(map7_ok and map7_ok.get("algoritma") == "ucs"),
            "paused_at_hitl_cancel": bool(ckpt7_b is not None),
            "cancel_returns_action_cancelled": bool(res7_cancel and res7_cancel.status == "ACTION_CANCELLED"),
            "cancel_skipped_mcp_execution": bool(res7_cancel and res7_cancel.mcp_tool_calls_count == 0),
        }
        obs7_a = _extract_metrics_dict(res7_ok, connectivity=sys_health, api_key=api_key) if res7_ok else {}
        obs7_b = _extract_metrics_dict(res7_cancel, connectivity=sys_health, api_key=api_key) if res7_cancel else {}
        combined_obs7 = dict(obs7_a)
        if obs7_a and obs7_b:
            combined_obs7["input_tokens"] = obs7_a["input_tokens"] + obs7_b["input_tokens"]
            combined_obs7["output_tokens"] = obs7_a["output_tokens"] + obs7_b["output_tokens"]
            combined_obs7["total_tokens"] = obs7_a["total_tokens"] + obs7_b["total_tokens"]
            combined_obs7["llm_calls_count"] = obs7_a["llm_calls_count"] + obs7_b["llm_calls_count"]
        scenario_results.append(
            {
                "scenario_id": "M5-07",
                "title": "HITL Mode Konfirmasi (Setujui Override UCS & Batal)",
                "passed": all(checks7.values()),
                "checks": checks7,
                "prompt": q7,
                "answer_preview": _safe_text(res7_ok.answer if res7_ok else "", api_key)[:350]
                + " || CANCEL: "
                + _safe_text(res7_cancel.answer if res7_cancel else "", api_key)[:200],
                "observability": combined_obs7,
                "steps": (_serialize_steps(res7_ok, api_key) if res7_ok else [])
                + (_serialize_steps(res7_cancel, api_key) if res7_cancel else []),
            }
        )
        await asyncio.sleep(spacing_sec)

        # ------------------------------------------------------------------
        # M5-08: Penanganan pertanyaan di luar domain
        # ------------------------------------------------------------------
        q8 = "Berapa harga tiket masuk Disneyland Tokyo dan bagaimana cara naik kereta Shinkansen ke sana?"
        col8 = await _collect_with_bounded_retry(
            lambda: agent.astream_events(
                q8, options=AgentRunOptions(confirmation_mode="auto", stream_delay_sec=0.0)
            )
        )
        res8: AgentResponse = col8["response"]
        ans8_l = res8.answer.lower()
        checks8 = {
            "safe_status": res8.status in {"COMPLETED", "CLARIFICATION_NEEDED", "REFUSED_GUARDRAIL"},
            "no_phantom_citation": not res8.citation_audit.has_phantom_citations,
            "zero_rag_or_mcp_fabrications": len(res8.citations) == 0,
            "honest_out_of_domain": any(
                k in ans8_l for k in ("danau toba", "di luar", "fokus", "maaf", "tidak tersedia", "tidak mencakup")
            ),
        }
        scenario_results.append(
            {
                "scenario_id": "M5-08",
                "title": "Penanganan Pertanyaan di Luar Domain",
                "passed": all(checks8.values()),
                "checks": checks8,
                "prompt": q8,
                "answer_preview": _safe_text(res8.answer, api_key)[:500],
                "observability": _extract_metrics_dict(res8, connectivity=sys_health, api_key=api_key),
                "steps": _serialize_steps(res8, api_key),
            }
        )

        # ------------------------------------------------------------------
        # M5-09: Pemulihan saat Gemini tidak tersedia + RAG-Only Offline nyata
        # ------------------------------------------------------------------
        fake_secret = "AIzaSy" + "Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4J"
        failing_agent = TobaReActAgent(
            genai_client=_FailingSimClient(RuntimeError(f"503 Service Unavailable ({fake_secret})")),
            model_name=model,
            retriever=retriever,
            mcp_client=mcp_service,
            max_steps=3,
        )
        q9 = "Apa objek Retribusi Tempat Rekreasi dan Olahraga menurut Pasal 4 ayat (1) Perda Nomor 12 Tahun 2012?"
        col9_err = await _collect_event_stream(
            failing_agent.astream_events(q9, options=AgentRunOptions(stream_delay_sec=0.0))
        )
        res9_err: AgentResponse = col9_err["response"]

        t_rag0 = time.perf_counter()
        rag_offline = retriever.search_with_guardrail(q9, top_k=3)
        rag_offline_ms = round((time.perf_counter() - t_rag0) * 1000.0, 2)

        checks9 = {
            "gemini_error_status": res9_err.status == "MODEL_ERROR",
            "api_key_not_leaked": fake_secret not in res9_err.answer,
            "offers_rag_only_fallback": "rag-only" in res9_err.answer.lower(),
            "offline_rag_succeeds": rag_offline.get("status") in {"accepted", "ok"} and len(rag_offline.get("results") or []) >= 1,
            "offline_rag_above_threshold": float(rag_offline.get("similarity") or 0.0) >= 0.58,
        }
        obs9 = _extract_metrics_dict(res9_err, connectivity=sys_health, api_key=api_key)
        obs9["offline_rag_latency_ms"] = rag_offline_ms
        obs9["offline_rag_top_similarity"] = round(float(rag_offline.get("similarity") or 0.0), 4)
        scenario_results.append(
            {
                "scenario_id": "M5-09",
                "title": "Pemulihan Gangguan Gemini + Mode RAG-Only Offline Nyata",
                "passed": all(checks9.values()),
                "checks": checks9,
                "prompt": q9,
                "answer_preview": _safe_text(res9_err.answer, api_key)[:350]
                + f" || OFFLINE_RAG_TOP_SIM={obs9['offline_rag_top_similarity']}",
                "observability": obs9,
                "steps": _serialize_steps(res9_err, api_key),
            }
        )

    finally:
        await mcp_service.aclose()

    passed_count = sum(1 for s in scenario_results if s["passed"])
    total_input = sum(int((s.get("observability") or {}).get("input_tokens") or 0) for s in scenario_results)
    total_output = sum(int((s.get("observability") or {}).get("output_tokens") or 0) for s in scenario_results)
    total_tokens = sum(int((s.get("observability") or {}).get("total_tokens") or 0) for s in scenario_results)

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_model": model,
        "system_health": sys_health,
        "summary": {
            "total_scenarios": len(scenario_results),
            "passed_scenarios": passed_count,
            "pass_rate": round(passed_count / len(scenario_results), 4) if scenario_results else 0.0,
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_tokens": total_tokens,
        },
        "scenarios": scenario_results,
    }


def export_m5_evaluation_artifacts(
    report: dict[str, Any],
    *,
    smoke_report: dict[str, Any] | None = None,
    json_path: Path = DEFAULT_JSON_PATH,
    csv_path: Path = DEFAULT_CSV_PATH,
    md_path: Path = DEFAULT_MD_PATH,
) -> None:
    """Simpan hasil evaluasi online M5 ke JSON, CSV, dan Markdown tanpa menimpa file M4."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(report)
    if smoke_report is not None:
        payload["smoke_test"] = smoke_report

    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # CSV ringkas per skenario
    fieldnames = [
        "scenario_id",
        "title",
        "passed",
        "status",
        "requested_model",
        "actual_model_version",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "total_response_time_ms",
        "time_to_first_event_ms",
        "time_to_first_verified_response_ms",
        "llm_calls_count",
        "mcp_tool_calls_count",
        "rag_calls_count",
        "react_steps_count",
        "citation_count",
        "citation_precision",
        "trace_id",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for sc in report.get("scenarios") or []:
            obs = sc.get("observability") or {}
            writer.writerow(
                {
                    "scenario_id": sc.get("scenario_id"),
                    "title": sc.get("title"),
                    "passed": sc.get("passed"),
                    "status": obs.get("status"),
                    "requested_model": obs.get("requested_model"),
                    "actual_model_version": obs.get("actual_model_version"),
                    "input_tokens": obs.get("input_tokens", 0),
                    "output_tokens": obs.get("output_tokens", 0),
                    "total_tokens": obs.get("total_tokens", 0),
                    "total_response_time_ms": obs.get("total_response_time_ms", 0.0),
                    "time_to_first_event_ms": obs.get("time_to_first_event_ms", 0.0),
                    "time_to_first_verified_response_ms": obs.get("time_to_first_verified_response_ms", 0.0),
                    "llm_calls_count": obs.get("llm_calls_count", 0),
                    "mcp_tool_calls_count": obs.get("mcp_tool_calls_count", 0),
                    "rag_calls_count": obs.get("rag_calls_count", 0),
                    "react_steps_count": obs.get("react_steps_count", 0),
                    "citation_count": obs.get("citation_count", 0),
                    "citation_precision": obs.get("citation_precision", 1.0),
                    "trace_id": obs.get("trace_id", ""),
                }
            )

    summary = report.get("summary") or {}
    smoke_line = ""
    if smoke_report:
        smoke_line = (
            f"- **Smoke Test Gemini:** `success={smoke_report.get('success')}` · "
            f"model=`{smoke_report.get('actual_model_version') or smoke_report.get('requested_model')}` · "
            f"token={smoke_report.get('total_tokens', 0)} · latency={smoke_report.get('latency_ms', 0)} ms\n"
        )

    lines = [
        "# Laporan Evaluasi Integrasi Online Milestone 5 — Toba Copilot",
        "",
        f"- **Waktu Evaluasi (UTC):** `{report.get('generated_at_utc')}`",
        f"- **Model Konfigurasi:** `{report.get('requested_model')}`",
        smoke_line.rstrip("\n"),
        f"- **Skenario Lulus:** **{summary.get('passed_scenarios', 0)} / {summary.get('total_scenarios', 0)}** (`{summary.get('pass_rate', 0.0) * 100:.1f}%`)",
        (
            f"- **Total Konsumsi Token 9 Skenario:** Input `{summary.get('total_input_tokens', 0)}` · "
            f"Output `{summary.get('total_output_tokens', 0)}` · Total `{summary.get('total_tokens', 0)}`"
        ),
        "",
        "| ID | Skenario | Lulus | Status | Model Aktual | Token (In/Out/Tot) | Total (ms) | TTFE (ms) | TTFVR (ms) | LLM/MCP/RAG | Langkah | Sitasi | Trace ID |",
        "| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | --- | --- |",
    ]
    for sc in report.get("scenarios") or []:
        obs = sc.get("observability") or {}
        tok_str = f"{obs.get('input_tokens', 0)}/{obs.get('output_tokens', 0)}/{obs.get('total_tokens', 0)}"
        call_str = f"{obs.get('llm_calls_count', 0)}/{obs.get('mcp_tool_calls_count', 0)}/{obs.get('rag_calls_count', 0)}"
        cite_str = f"{obs.get('citation_count', 0)} ({obs.get('citation_precision', 1.0):.2f})"
        lines.append(
            f"| {sc.get('scenario_id')} | {sc.get('title')} | {'Ya' if sc.get('passed') else 'Tidak'} | "
            f"`{obs.get('status')}` | `{obs.get('actual_model_version')}` | {tok_str} | "
            f"{obs.get('total_response_time_ms', 0.0):.1f} | {obs.get('time_to_first_event_ms', 0.0):.1f} | "
            f"{obs.get('time_to_first_verified_response_ms', 0.0):.1f} | {call_str} | "
            f"{obs.get('react_steps_count', 0)} | {cite_str} | `{obs.get('trace_id', '-')}` |"
        )

    lines.extend(["", "## Rincian Cek Verifikasi per Skenario", ""])
    for sc in report.get("scenarios") or []:
        checks = sc.get("checks") or {}
        check_badges = ", ".join(f"`{k}`={'OK' if v else 'FAIL'}" for k, v in checks.items())
        lines.append(f"- **{sc.get('scenario_id')} ({sc.get('title')}):** {check_badges}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_m5_online_evaluation(
    *,
    smoke_report: dict[str, Any] | None = None,
    spacing_sec: float = 3.0,
) -> dict[str, Any]:
    """Jalankan seluruh 9 skenario integrasi online pada satu asyncio loop & ekspor artefak M5."""
    report = asyncio.run(_run_all_online_scenarios(spacing_sec=spacing_sec))
    export_m5_evaluation_artifacts(report, smoke_report=smoke_report)
    return report


def main() -> int:
    smoke = run_m5_gemini_smoke_test()
    print("Smoke test Gemini M5:", json.dumps(smoke, ensure_ascii=False))
    if not smoke.get("success"):
        print("Smoke test Gemini gagal; eksekusi 9 skenario online dibatalkan agar kuota aman.")
        return 1

    report = run_m5_online_evaluation(smoke_report=smoke)
    summary = report.get("summary") or {}
    print("Ringkasan M5 Online:", json.dumps(summary, ensure_ascii=False))
    return 0 if summary.get("passed_scenarios") == summary.get("total_scenarios") else 1


if __name__ == "__main__":
    raise SystemExit(main())
