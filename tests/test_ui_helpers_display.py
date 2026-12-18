"""Uji pemformatan tampilan: LaTeX inline, istilah internal, chip sitasi, dan streaming parsial."""

from __future__ import annotations

from src.citation_guard import EvidenceRecord
from src.ui_helpers import (
    build_activity_message,
    clean_inline_latex,
    format_answer_for_display,
    format_streaming_answer,
    humanize_jargon,
)


def _rec(cid: str = "MCP:hitung_rute_optimal") -> EvidenceRecord:
    return EvidenceRecord(
        citation_id=cid,
        source_kind="mcp",
        label="Rute",
        excerpt="x",
        metadata={},
    )


def test_latex_arrows_become_unicode() -> None:
    assert clean_inline_latex(r"Parapat $\rightarrow$ Tomok \to Muara") == "Parapat → Tomok → Muara"
    assert clean_inline_latex(r"5\% $\approx$ 6") == "5% ≈ 6"
    assert "$" not in clean_inline_latex(r"$\geq$ 3")


def test_internal_jargon_is_humanized() -> None:
    out = humanize_jargon("Moda `osrm_verified_road` dan estimated_ferry_crossing (Milestone 1/5)")
    assert "osrm_verified_road" not in out and "estimated_ferry_crossing" not in out
    assert "Milestone" not in out


def test_repeated_chips_are_thinned_per_paragraph() -> None:
    rec = _rec()
    raw = "\n".join(f"- ruas {i} [MCP:hitung_rute_optimal]" for i in range(5))
    shown = format_answer_for_display(raw, [rec], interactive_citations=True)
    assert shown.count("toba-inline-cite") == 1


def test_distinct_chips_are_kept() -> None:
    recs = [_rec("MCP:hitung_rute_optimal"), _rec("MCP:optimasi_paket_wisata")]
    raw = "rute [MCP:hitung_rute_optimal] dan paket [MCP:optimasi_paket_wisata]"
    shown = format_answer_for_display(raw, recs, interactive_citations=True)
    assert shown.count("toba-inline-cite") == 2


def test_streaming_hides_unclosed_citation_tag() -> None:
    shown = format_streaming_answer("Jarak 75 km [MCP:hitung_ru", [_rec()])
    assert "[MCP" not in shown and shown.startswith("Jarak 75 km")


def test_pending_activity_does_not_duplicate_title() -> None:
    msg = build_activity_message([], is_pending=True, status_text="Langkah 1: model menalar")
    assert msg is not None
    assert msg["content"].strip("- ").strip() != msg["metadata"]["title"]


def test_plus_minus_distance_becomes_sekitar():
    from src.ui_helpers import humanize_jargon

    out = humanize_jargon("Jarak (±10,24 km) dan ±43,32 km, toleransi ±5%.")
    assert "sekitar 10,24 km" in out and "sekitar 43,32 km" in out
    assert "±5%" in out


def test_catatan_moved_to_own_paragraph():
    from src.ui_helpers import humanize_jargon

    out = humanize_jargon("Total 75 km. Catatan: jadwal feri berubah.")
    assert "\n\nCatatan: jadwal feri berubah." in out
