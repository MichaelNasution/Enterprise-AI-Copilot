"""Uji pemformatan tampilan: LaTeX inline, istilah internal, chip sitasi, dan streaming parsial."""

from __future__ import annotations

from types import SimpleNamespace

from src.citation_guard import EvidenceRecord
from src.ui_helpers import (
    build_activity_message,
    build_follow_up_suggestions,
    clean_inline_latex,
    default_tool_states,
    format_answer_for_display,
    format_streaming_answer,
    humanize_jargon,
    render_mcp_status_html,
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


def test_activity_uses_human_route_label_duration_and_hides_tool_name() -> None:
    step = SimpleNamespace(
        action="hitung_rute_optimal",
        action_input={"titik_awal": "Parapat", "daftar_tujuan": ["Bukit_Holbung"]},
        duration_ms=240.0,
        is_error=False,
    )
    activity = build_activity_message([step])
    assert activity is not None
    assert "Menghitung rute Parapat ke Bukit Holbung · selesai · 0,2 dtk" in activity["content"]
    assert "hitung_rute_optimal" not in activity["content"]


def test_mcp_status_count_matches_registered_agent_tool_list() -> None:
    tool_states = default_tool_states()
    system_health = {
        "gemini": {"status": "configured", "model": "offline"},
        "rag": {"status": "ready", "chunk_count": 1},
        "mcp": {
            "status": "ready",
            "tools": [
                "cek_detail_lokasi",
                "cari_katalog_wisata",
                "optimasi_paket_wisata",
                "hitung_rute_optimal",
            ],
        },
    }

    rendered = render_mcp_status_html(tool_states, system_health, "Full Agent (Online)")

    assert f"{len(tool_states)} alat" in rendered
    assert len(tool_states) == 5


def test_follow_up_suggestions_are_rule_based_by_last_action_type() -> None:
    route_step = SimpleNamespace(
        action="hitung_rute_optimal",
        action_input={
            "titik_awal": "Parapat",
            "daftar_tujuan": ["Tomok", "Bukit_Holbung"],
        },
    )
    package_step = SimpleNamespace(action="optimasi_paket_wisata", action_input={})
    regulation_step = SimpleNamespace(action="cari_dokumen_pengetahuan", action_input={})

    route_suggestions = build_follow_up_suggestions([route_step])
    assert route_suggestions == [
        "Susun paket wisata di sekitar Bukit Holbung",
        "Hitung rute pulang dari Bukit Holbung ke Parapat",
    ]
    assert build_follow_up_suggestions([package_step]) == [
        "Tampilkan paket paling hemat",
        "Prioritaskan kualitas",
        "Rute antar destinasi dalam paket",
    ]
    assert build_follow_up_suggestions([regulation_step]) == []
    assert all(len(suggestion) <= 60 for suggestion in route_suggestions)


def test_route_follow_up_omits_incomplete_or_overlong_return_chip() -> None:
    missing_origin = SimpleNamespace(
        action="hitung_rute_optimal",
        action_input={"daftar_tujuan": ["Bukit_Holbung"]},
    )
    missing_destination = SimpleNamespace(
        action="hitung_rute_optimal",
        action_input={"titik_awal": "Parapat", "daftar_tujuan": []},
    )
    overlong_destination = SimpleNamespace(
        action="hitung_rute_optimal",
        action_input={
            "titik_awal": "Parapat",
            "daftar_tujuan": ["Destinasi " + ("SangatPanjang" * 5)],
        },
    )

    assert build_follow_up_suggestions([missing_origin]) == [
        "Susun paket wisata di sekitar Bukit Holbung"
    ]
    assert build_follow_up_suggestions([missing_destination]) == [
        "Susun paket wisata di sekitar destinasi ini"
    ]
    assert build_follow_up_suggestions([overlong_destination]) == []


def test_plus_minus_distance_becomes_sekitar():
    from src.ui_helpers import humanize_jargon

    out = humanize_jargon("Jarak (±10,24 km) dan ±43,32 km, toleransi ±5%.")
    assert "sekitar 10,24 km" in out and "sekitar 43,32 km" in out
    assert "±5%" in out


def test_catatan_moved_to_own_paragraph():
    from src.ui_helpers import humanize_jargon

    out = humanize_jargon("Total 75 km. Catatan: jadwal feri berubah.")
    assert "\n\nCatatan: jadwal feri berubah." in out


def test_soft_wrap_joined_but_lists_kept():
    from src.ui_helpers import join_soft_wraps

    assert join_soft_wraps("Peraturan Daerah Kabupaten\nToba Samosir Nomor 12") == (
        "Peraturan Daerah Kabupaten Toba Samosir Nomor 12"
    )
    lst = "Rute:\n- Parapat ke Tomok\n- Tomok ke Pangururan"
    assert join_soft_wraps(lst) == lst
    para = "Satu.\n\nDua."
    assert join_soft_wraps(para) == para


def test_snapshot_wording_and_long_note_shortened():
    from src.ui_helpers import humanize_jargon

    out = humanize_jargon("Menurut snapshot dataset, tarif Rp5.000.")
    assert "snapshot" not in out and "data pariwisata kami" in out
    long_note = (
        "Catatan: Kemunculan regulasi daerah dan harga snapshot satu destinasi dalam satu jawaban "
        "tidak membuktikan apakah destinasi tersebut dikelola oleh Pemda atau masih bertarif sama "
        "hari ini. Tarif dapat berubah sewaktu-waktu."
    )
    short = humanize_jargon(long_note)
    assert len(short) < len(long_note) and "cek ulang ke pengelola" in short


def test_snapshot_variants_all_humanized():
    from src.ui_helpers import humanize_jargon

    for raw in (
        "merupakan snapshot dari dataset internal pariwisata Danau Toba dan dapat berubah.",
        "menurut snapshot dataset, tarif Rp5.000",
        "harga snapshot satu destinasi",
    ):
        assert "napshot" not in humanize_jargon(raw)
    assert humanize_jargon("merupakan snapshot dari dataset internal pariwisata Danau Toba dan dapat berubah.") == (
        "merupakan data pariwisata kami dan dapat berubah."
    )


def test_display_normalizes_snapshot_disclaimer_without_changing_raw_text():
    raw = "Tarif ini merupakan snapshot dataset internal dan dapat berubah."
    shown = format_answer_for_display(raw)
    assert raw.startswith("Tarif ini merupakan snapshot")
    assert shown == (
        "Catatan: tarif dan status berasal dari data pariwisata kami, "
        "bukan data langsung pengelola, dan dapat berubah."
    )


def test_disclaimer_normalization_preserves_currency_and_formatted_numbers():
    raw = (
        "Tarif Rp5.000 hingga Rp10.000 dan biaya 1.000.000 serta jarak 75,42 "
        "menurut snapshot dataset internal."
    )
    shown = format_answer_for_display(raw)
    for value in ("Rp5.000", "Rp10.000", "1.000.000", "75,42"):
        assert value in shown
    assert "Catatan: tarif dan status berasal dari data pariwisata kami" in shown


def test_citation_chip_punctuation_has_no_leading_space():
    rec = _rec()
    shown = format_answer_for_display(
        "Rute selesai [MCP:hitung_rute_optimal] .",
        [rec],
        interactive_citations=True,
    )
    assert "</a>." in shown
    assert "</a> ." not in shown


def test_generic_route_citation_resolves_to_latest_unique_record():
    routes = [
        EvidenceRecord(
            citation_id="MCP:hitung_rute_optimal | Balige -> Muara",
            source_kind="mcp_tool",
            label="Balige ke Muara",
            excerpt="Balige -> Muara",
            metadata={"tool": "hitung_rute_optimal"},
        ),
        EvidenceRecord(
            citation_id="MCP:hitung_rute_optimal | Muara -> Parapat",
            source_kind="mcp_tool",
            label="Muara ke Parapat",
            excerpt="Muara -> Parapat",
            metadata={"tool": "hitung_rute_optimal"},
        ),
    ]
    shown = format_answer_for_display(
        "Rute terakhir [MCP:hitung_rute_optimal]",
        routes,
        interactive_citations=True,
    )
    assert "toba-inline-cite'>[1]</a>" in shown
    assert "Muara -&gt; Parapat" in shown
    assert "Balige -> Muara" not in shown


def test_display_shows_each_distinct_route_banner():
    routes = [
        {"kind": "route", "lintasan": ["Balige", "Muara"]},
        {"kind": "route", "lintasan": ["Muara", "Parapat"]},
    ]
    shown = format_answer_for_display(
        "Dua ruas perjalanan berhasil dihitung.",
        map_payload=routes[-1],
        map_payloads=routes,
    )
    assert shown.count("class='toba-route-banner'") == 2
    assert "Balige · Muara" in shown
    assert "Muara · Parapat" in shown


def test_multi_id_citation_tag_is_split_and_phantom_removed():
    from src.citation_guard import EvidenceRecord, verify_and_clean_citations

    class _Registry:
        def __init__(self) -> None:
            self._rec = EvidenceRecord(
                citation_id="D06-c123",
                source_kind="rag_document",
                label="Panduan CHSE",
                excerpt="toilet harus bersih",
            )

        def lookup(self, raw_tag: str):
            return self._rec if raw_tag.strip() == "D06-c123" else None

    result = verify_and_clean_citations(
        "Toilet dibersihkan minimal 3 kali sehari [D06-c123, D07-c066].", _Registry()
    )
    assert "D07-c066" not in result.cleaned_answer
    assert "D06-c123" in result.cleaned_answer
    assert "D07-c066" in result.phantom_citations
    assert result.has_phantom_citations
