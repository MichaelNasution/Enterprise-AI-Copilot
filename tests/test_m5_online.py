"""Pengujian integrasi online Milestone 5 dengan Gemini API, FastMCP stdio, SQLite, & ChromaDB asli."""

from __future__ import annotations

import pytest

from analysis.evaluate_m5_online import (
    DEFAULT_CSV_PATH,
    DEFAULT_JSON_PATH,
    DEFAULT_MD_PATH,
    DEFAULT_SMOKE_PATH,
    run_m5_gemini_smoke_test,
    run_m5_online_evaluation,
)


pytestmark = pytest.mark.online


@pytest.fixture(scope="module")
def m5_online_bundle():
    """Jalankan smoke test + 9 skenario online sekali per sesi uji agar hemat kuota Gemini."""
    smoke = run_m5_gemini_smoke_test()
    if not smoke.get("success"):
        pytest.fail(f"Smoke test Gemini M5 gagal: {smoke.get('error')}")
    report = run_m5_online_evaluation(smoke_report=smoke)
    return {"smoke": smoke, "report": report}


def test_m5_online_smoke_and_artifacts_created(m5_online_bundle):
    smoke = m5_online_bundle["smoke"]
    assert smoke["success"] is True
    assert smoke["total_tokens"] > 0
    assert DEFAULT_SMOKE_PATH.is_file()
    assert DEFAULT_JSON_PATH.is_file()
    assert DEFAULT_CSV_PATH.is_file()
    assert DEFAULT_MD_PATH.is_file()


@pytest.mark.parametrize(
    "scenario_id",
    ["M5-01", "M5-02", "M5-03", "M5-04", "M5-05", "M5-06", "M5-07", "M5-08", "M5-09"],
)
def test_m5_online_scenario_passed(m5_online_bundle, scenario_id: str):
    report = m5_online_bundle["report"]
    by_id = {sc["scenario_id"]: sc for sc in report["scenarios"]}
    sc = by_id[scenario_id]
    assert sc["passed"] is True, f"{scenario_id} gagal cek: {sc['checks']} | preview={sc.get('answer_preview')}"
