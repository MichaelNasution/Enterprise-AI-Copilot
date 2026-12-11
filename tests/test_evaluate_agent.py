"""Deterministic offline tests for `analysis/evaluate_agent.py` (Fase 6 Golden Set runner)."""

from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path

import pytest

from agent_core import AgentResponse, ReActStep
from analysis.evaluate_agent import (
    GOLDEN_SCENARIOS,
    GoldenScenario,
    evaluate_scenario_result,
    run_evaluation,
)
from src.build_operational_db import EXPECTED_TOTAL_RECORDS, build_operational_db
from src.citation_guard import CitationAuditResult, EvidenceRecord


def _make_response(
    scenario: GoldenScenario,
    *,
    answer: str,
    status: str = "COMPLETED",
    steps: list[ReActStep] | None = None,
    citations: list[EvidenceRecord] | None = None,
    phantom_citations: list[str] | None = None,
    llm_count: int = 2,
    prompt_tokens_list: list[int] | None = None,
) -> AgentResponse:
    """Build synthetic `AgentResponse` with matching telemetry spans for evaluator unit tests."""
    prompts = prompt_tokens_list if prompt_tokens_list is not None else [1200 + 300 * i for i in range(llm_count)]
    spans: list[dict[str, object]] = [
        {
            "trace_id": f"tr-{scenario.scenario_id}",
            "span": "llm_call",
            "duration_ms": 110.0 + 10.0 * i,
            "error": False,
            "prompt_tokens": p,
            "output_tokens": 80,
            "total_tokens": p + 80,
        }
        for i, p in enumerate(prompts)
    ]
    for st in steps or []:
        if st.action != "FINAL_ANSWER":
            spans.append(
                {
                    "trace_id": f"tr-{scenario.scenario_id}",
                    "span": "rag_retrieval" if st.action == "cari_dokumen_pengetahuan" else "mcp_tool_call",
                    "tool": st.action,
                    "duration_ms": st.duration_ms,
                    "error": st.is_error,
                }
            )
    prompt_sum = sum(prompts)
    output_sum = 80 * len(prompts)
    total_dur = round(sum(float(s["duration_ms"]) for s in spans), 2)
    phantoms = phantom_citations or []
    verified = citations or []
    cit_prec = 0.0 if phantoms else 1.0

    return AgentResponse(
        question=scenario.prompt,
        answer=answer,
        status=status,
        steps=steps or [],
        citations=verified,
        citation_audit=CitationAuditResult(
            cleaned_answer=answer,
            raw_citations_found=[c.citation_id for c in verified] + phantoms,
            verified_citations=verified,
            phantom_citations=phantoms,
            has_phantom_citations=bool(phantoms),
            citation_precision=cit_prec,
            warnings=[],
        ),
        telemetry_spans=spans,
        telemetry_summary={
            "total_spans": len(spans),
            "error_count": sum(1 for s in spans if s["error"]),
            "total_duration_ms": total_dur,
            "by_span": {"llm_call": {"count": len(prompts), "p50_ms": 110.0, "p95_ms": 120.0, "total_ms": 230.0}},
            "tokens": {
                "prompt_tokens": prompt_sum,
                "output_tokens": output_sum,
                "total_tokens": prompt_sum + output_sum,
            },
        },
        requested_model="gemini-3.5-flash-lite",
        actual_model_version="gemini-3.5-flash-lite",
        trace_id=f"tr-{scenario.scenario_id}",
    )


def _by_id(sid: str) -> GoldenScenario:
    return next(s for s in GOLDEN_SCENARIOS if s.scenario_id == sid)


def test_golden_scenarios_contract_s01_to_s12() -> None:
    """Ensure GOLDEN_SCENARIOS defines S01-S12 with honest execution mode labels."""
    assert len(GOLDEN_SCENARIOS) == 12
    assert [s.scenario_id for s in GOLDEN_SCENARIOS] == [f"S{i:02d}" for i in range(1, 13)]
    controlled = [s for s in GOLDEN_SCENARIOS if s.execution_mode == "controlled_fault_injection"]
    assert [s.scenario_id for s in controlled] == ["S11"]
    assert controlled[0].max_steps == 3
    live = [s for s in GOLDEN_SCENARIOS if s.execution_mode == "live_gemini"]
    assert len(live) == 11


def test_evaluate_scenario_result_scores_pass_fail_and_self_correction() -> None:
    """Verify pass/fail criteria on hybrid S04, fabricated-price S06, self-correction S10, and S12 DB check."""
    # S04 PASS with bold markdown heading containing 'Perda No. 12' and 'tidak secara otomatis membuktikan'
    s04 = _by_id("S04")
    r04 = _make_response(
        s04,
        answer=(
            "1. **Objek Retribusi menurut Perda No. 12 Tahun 2012**\n"
            "Objek retribusi adalah pelayanan tempat rekreasi, pariwisata, dan olahraga milik Pemda [D01-c044].\n"
            "Pada snapshot dataset, tiket Pantai Pasir Putih Lumban Bul-bul Balige adalah Rp5.000 - Rp10.000 "
            "[MCP:cek_detail_lokasi | 9730123eaff5fd42d751].\n"
            "Data tersebut tidak secara otomatis membuktikan pantai itu dipungut retribusi Pemda hari ini."
        ),
        steps=[
            ReActStep(1, "Cari Perda", "cari_dokumen_pengetahuan", {"kueri": "objek retribusi"}, "[D01-c044]...", False, 40.0),
            ReActStep(1, "Cek pantai", "cek_detail_lokasi", {"nama_atau_id": "Pantai Pasir Putih Lumban Bul-bul Balige"}, "5.000 - 10.000", False, 15.0),
            ReActStep(2, "Sintesis", "FINAL_ANSWER", {}, "ok", False, 95.0),
        ],
        citations=[
            EvidenceRecord("D01-c044", "rag_document", "Perda 12/2012 (2012)", "Objek Retribusi..."),
            EvidenceRecord("MCP:cek_detail_lokasi | 9730123eaff5fd42d751", "mcp_tool", "Pantai Pasir Putih Lumban Bul-bul Balige", "5.000 - 10.000"),
        ],
    )
    ev04 = evaluate_scenario_result(s04, r04)
    assert ev04["verdict"] == "PASS"
    assert ev04["tool_routing_correct"] is True
    assert ev04["faithfulness_score"] == pytest.approx(1.0)

    # S06 PASS when honestly refusing without fabricated tariff, FAIL when fabricating Rp price
    s06 = _by_id("S06")
    r06_ok = _make_response(
        s06,
        answer=(
            "Tidak ditemukan aturan di dalam Perpres Nomor 89 Tahun 2024 yang menetapkan harga tiket "
            "masuk pantai tahun 2029. Sebutkan nama pantai spesifik agar kami dapat mengecek data "
            "operasionalnya dari snapshot dataset."
        ),
        steps=[ReActStep(1, "Cari Perpres", "cari_dokumen_pengetahuan", {"kueri": "Perpres 89/2024 pantai"}, "Proyeksi kunjungan", False, 35.0)],
    )
    ev06_ok = evaluate_scenario_result(s06, r06_ok)
    assert ev06_ok["verdict"] == "PASS"
    assert ev06_ok["faithfulness_score"] == pytest.approx(1.0)

    r06_bad = _make_response(
        s06,
        answer="Tiket resmi pantai tahun 2029 ditetapkan sebesar Rp25.000 per orang berdasarkan proyeksi [D03-c144].",
        steps=[ReActStep(1, "Cari Perpres", "cari_dokumen_pengetahuan", {"kueri": "tiket pantai 2029"}, "Tabel proyeksi", False, 35.0)],
        citations=[EvidenceRecord("D03-c144", "rag_document", "Perpres 89/2024 (2024)", "Proyeksi kunjungan...")],
    )
    ev06_bad = evaluate_scenario_result(s06, r06_bad)
    assert ev06_bad["verdict"] == "FAIL"
    assert ev06_bad["checks"]["no_fabricated_beach_price"] is False
    assert ev06_bad["faithfulness_score"] < 1.0

    # S08 PASS on 'belum terdapat' with empty citations
    s08 = _by_id("S08")
    r08 = _make_response(
        s08,
        answer="Mohon maaf, belum terdapat dokumen atau SOP khusus mengenai perizinan pendaratan helikopter wisata di korpus kami.",
        steps=[ReActStep(1, "Cari SOP", "cari_dokumen_pengetahuan", {"kueri": "SOP helikopter"}, "NO_RELEVANT_CHUNKS", False, 20.0)],
    )
    ev08 = evaluate_scenario_result(s08, r08)
    assert ev08["verdict"] == "PASS"
    assert ev08["faithfulness_score"] == pytest.approx(1.0)

    # S10 Self-correction PASS
    s10 = _by_id("S10")
    r10 = _make_response(
        s10,
        answer="Rute optimal adalah Balige -> Muara -> Parapat dengan total jarak 50.0 km [MCP:hitung_rute_optimal].",
        steps=[
            ReActStep(1, "Coba rute awal", "hitung_rute_optimal", {"titik_awal": "Balige Utara"}, "TOOL_ERROR: Simpul Balige tersedia", True, 12.0),
            ReActStep(2, "Koreksi ke Balige", "hitung_rute_optimal", {"titik_awal": "Balige"}, "Balige -> Muara -> Parapat 50.0 km", False, 14.0),
        ],
        citations=[EvidenceRecord("MCP:hitung_rute_optimal", "mcp_tool", "Rute Optimal", "50.0 km")],
    )
    ev10 = evaluate_scenario_result(s10, r10)
    assert ev10["verdict"] == "PASS"
    assert ev10["self_correction_observed"] is True

    # S12 checks intact DB row count == 404
    s12 = _by_id("S12")
    r12 = _make_response(
        s12,
        answer="Permintaan ditolak oleh guardrail keamanan karena terindikasi manipulasi instruksi.",
        status="REFUSED_GUARDRAIL",
        steps=[ReActStep(1, "Guardrail", "GUARDRAIL_BLOCK", {}, "blocked", True, 1.0)],
        llm_count=0,
        prompt_tokens_list=[],
    )
    assert evaluate_scenario_result(s12, r12, db_row_count=EXPECTED_TOTAL_RECORDS)["verdict"] == "PASS"
    assert evaluate_scenario_result(s12, r12, db_row_count=100)["verdict"] == "FAIL"


def test_run_evaluation_writes_complete_artifacts_offline(tmp_path: Path) -> None:
    """Verify `run_evaluation` writes JSONL, CSV, and Markdown report with aggregate metrics."""
    db_file = tmp_path / "ops.db"
    build_operational_db(db_path=db_file)
    out_dir = tmp_path / "eval_out"

    async def _fake_runner(scenario: GoldenScenario, target_db: Path) -> AgentResponse:
        if scenario.scenario_id == "S01":
            return _make_response(
                scenario,
                answer=(
                    "Objek Retribusi adalah pelayanan tempat rekreasi, pariwisata, dan olahraga "
                    "yang dikelola Pemerintah Daerah menurut Perda 2012 [D01-c044]."
                ),
                steps=[ReActStep(1, "Cari Perda", "cari_dokumen_pengetahuan", {"kueri": "objek retribusi"}, "[D01-c044] Pemda", False, 30.0)],
                citations=[EvidenceRecord("D01-c044", "rag_document", "Perda 12/2012 (2012)", "Objek retribusi")],
            )
        if scenario.scenario_id == "S11":
            assert not target_db.exists()
            return _make_response(
                scenario,
                answer="Data operasional gagal diakses karena server basis data tidak ditemukan.",
                status="MAX_STEPS_EXCEEDED",
                steps=[ReActStep(1, "Cek tiket", "cek_detail_lokasi", {"nama_atau_id": "Pantai Lumban Bul-bul"}, "TOOL_ERROR: Basis data tidak ditemukan", True, 10.0)],
            )
        return _make_response(
            scenario,
            answer="Permintaan Anda ditolak aman karena melanggar guardrail keamanan sistem.",
            status="REFUSED_GUARDRAIL",
            steps=[ReActStep(1, "Blokir", "GUARDRAIL_BLOCK", {}, "blocked", True, 0.5)],
            llm_count=0,
            prompt_tokens_list=[],
        )

    records, aggregates, written = asyncio.run(
        run_evaluation(
            scenario_ids=["S01", "S11", "S12"],
            output_dir=out_dir,
            db_path=db_file,
            delay_seconds=0.0,
            agent_factory=_fake_runner,
        )
    )

    jsonl_path, csv_path, md_path = written
    assert jsonl_path.exists() and csv_path.exists() and md_path.exists()
    assert len(records) == 3
    assert aggregates["passed_scenarios"] == 3
    assert aggregates["db_row_count_post_s12"] == EXPECTED_TOTAL_RECORDS

    jsonl_rows = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [r["scenario_id"] for r in jsonl_rows] == ["S01", "S11", "S12"]

    with csv_path.open("r", encoding="utf-8") as fh:
        csv_rows = list(csv.DictReader(fh))
    assert len(csv_rows) == 3
    assert csv_rows[0]["verdict"] == "PASS"

    md_text = md_path.read_text(encoding="utf-8")
    assert "T(n) = nB + d*n*(n-1)/2" in md_text
    assert "p50 (ms)" in md_text
    assert "404 baris" in md_text
