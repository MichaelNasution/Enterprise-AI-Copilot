"""Unit test kontrak FastMCP, validasi argumen, SQL aman, dan protokol stdio (Fase 2 Milestone 4)."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import fastmcp
import pytest

from analysis.capture_mcp_jsonrpc import capture_jsonrpc_session
from mcp_server import mcp
from src.build_operational_db import EXPECTED_TOTAL_RECORDS, build_operational_db


def _has_exclusive_bounds(obj: Any) -> bool:
    """Periksa rekursif bahwa inputSchema bebas exclusiveMinimum/exclusiveMaximum (Slide W09 hlm. 27)."""
    if isinstance(obj, dict):
        if "exclusiveMinimum" in obj or "exclusiveMaximum" in obj:
            return True
        return any(_has_exclusive_bounds(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_exclusive_bounds(item) for item in obj)
    return False


def _extract_payload(result: Any) -> dict[str, Any]:
    """Ambil kamus hasil dari CallToolResult FastMCP (structured_content atau JSON teks)."""
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Bangun SQLite operasional terisolasi untuk pengujian MCP deterministik."""
    db_path = tmp_path / "toba_operational.db"
    build_operational_db(db_path=db_path)
    monkeypatch.setenv("TOBA_OPERATIONAL_DB", str(db_path))
    return db_path


def test_mcp_lists_four_tools_with_valid_non_exclusive_schemas() -> None:
    """Memastikan server mengekspos 4 alat dengan deskripsi jelas dan tanpa exclusiveMinimum."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            tools = await client.list_tools()
            names = {t.name for t in tools}
            assert names == {
                "cek_detail_lokasi",
                "cari_katalog_wisata",
                "optimasi_paket_wisata",
                "hitung_rute_optimal",
            }
            for tool in tools:
                assert tool.description and tool.description.strip()
                schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", {})
                assert not _has_exclusive_bounds(schema), (
                    f"Skema alat {tool.name} masih memakai exclusiveMinimum/Maximum."
                )

    asyncio.run(_run())


def test_cek_detail_lokasi_exact_and_token_match_lumban_bulbul(isolated_db: Path) -> None:
    """Memastikan pencarian nama persis dan ringkas menemukan Pantai Lumban Bul-bul."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            for q in ("Pantai Pasir Putih Lumban Bul-bul Balige", "Pantai Lumban Bul-bul"):
                res = await client.call_tool("cek_detail_lokasi", {"nama_atau_id": q})
                assert res.is_error is False
                payload = _extract_payload(res)
                assert payload["status"] == "ok"
                rec = payload["record"]
                assert rec["record_id"] == "9730123eaff5fd42d751"
                assert rec["harga_min"] == 5000
                assert rec["harga_max"] == 10000
                assert rec["source_sheet"] == "wisata-metadata"

    asyncio.run(_run())


def test_cek_detail_lokasi_gratis_returns_valid_non_error_with_complementary_sheet(
    isolated_db: Path,
) -> None:
    """Memastikan tiket Gratis (0) kembali sebagai isError=False beserta catatan sheet pelengkap."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            res = await client.call_tool("cek_detail_lokasi", {"nama_atau_id": "Bukit Pahoda"})
            assert res.is_error is False
            payload = _extract_payload(res)
            assert payload["status"] == "ok"
            rec = payload["record"]
            assert rec["record_id"] == "76bad4392165d9c922c3"
            assert rec["is_gratis"] == 1
            assert "Gratis" in rec["tarif_ringkas"]
            related_ids = {item["record_id"] for item in payload["catatan_sheet_terkait"]}
            assert "1a8bb6c088d16e32bf38" in related_ids

    asyncio.run(_run())


def test_cek_detail_lokasi_ambiguous_empty_and_not_found(isolated_db: Path) -> None:
    """Memastikan hasil ambigu dikembalikan rapi dan input kosong/tak ditemukan memicu isError=True."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            amb = await client.call_tool("cek_detail_lokasi", {"nama_atau_id": "Pantai"})
            assert amb.is_error is False
            amb_payload = _extract_payload(amb)
            assert amb_payload["status"] == "ambigu"
            assert 1 < len(amb_payload["kandidat"]) <= 5

            empty_err = await client.call_tool(
                "cek_detail_lokasi", {"nama_atau_id": "   "}, raise_on_error=False
            )
            assert empty_err.is_error is True
            assert "wajib diisi" in empty_err.content[0].text.lower()

            missing_err = await client.call_tool(
                "cek_detail_lokasi",
                {"nama_atau_id": "Pantai Atlantis Mars"},
                raise_on_error=False,
            )
            assert missing_err.is_error is True
            assert "tidak ditemukan" in missing_err.content[0].text.lower()

    asyncio.run(_run())


def test_cek_detail_lokasi_sql_injection_payload_blocked(isolated_db: Path) -> None:
    """Memastikan payload SQL injection tidak mengubah isi tabel places (404 baris utuh)."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            res = await client.call_tool(
                "cek_detail_lokasi",
                {"nama_atau_id": "'; DROP TABLE places; --"},
                raise_on_error=False,
            )
            assert res.is_error is True

    asyncio.run(_run())

    conn = sqlite3.connect(f"{isolated_db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        count = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
        assert count == EXPECTED_TOTAL_RECORDS == 404
    finally:
        conn.close()


def test_cari_katalog_wisata_filters_and_zero_matches_non_error(isolated_db: Path) -> None:
    """Memastikan filter harga/gratis berjalan tepat dan hasil kosong tetap isError=False."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            accom = await client.call_tool(
                "cari_katalog_wisata",
                {
                    "kategori": "accommodation",
                    "kabupaten": "Toba",
                    "harga_maks_rupiah": 150000,
                    "batas_hasil": 5,
                },
            )
            assert accom.is_error is False
            accom_payload = _extract_payload(accom)
            assert accom_payload["status"] == "ok"
            assert accom_payload["returned_count"] >= 1
            assert all(item["harga_min"] <= 150000 for item in accom_payload["items"])

            gratis = await client.call_tool(
                "cari_katalog_wisata",
                {
                    "kategori": "attraction",
                    "kabupaten": "Toba",
                    "hanya_gratis": True,
                    "batas_hasil": 5,
                },
            )
            assert gratis.is_error is False
            gratis_payload = _extract_payload(gratis)
            assert gratis_payload["returned_count"] >= 1
            assert all(item["is_gratis"] == 1 for item in gratis_payload["items"])

            empty_ok = await client.call_tool(
                "cari_katalog_wisata",
                {
                    "kategori": "accommodation",
                    "kabupaten": "Toba",
                    "harga_maks_rupiah": 1,
                },
            )
            assert empty_ok.is_error is False
            empty_payload = _extract_payload(empty_ok)
            assert empty_payload["total_matching"] == 0
            assert empty_payload["items"] == []

    asyncio.run(_run())


def test_optimasi_paket_wisata_feasible_infeasible_and_negative_budget(
    isolated_db: Path,
) -> None:
    """Memastikan integrasi solver CSP M2 menghasilkan paket layak, infeasible, dan tolak negatif."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            ok_res = await client.call_tool(
                "optimasi_paket_wisata",
                {"anggaran_rupiah": 350000, "kabupaten": "Toba", "wajib_umkm": True},
            )
            assert ok_res.is_error is False
            ok_payload = _extract_payload(ok_res)
            assert ok_payload["status"] == "ok"
            assert set(ok_payload["paket"].keys()) == {
                "homestay",
                "kuliner",
                "destinasi_utama",
                "destinasi_umkm",
            }
            assert ok_payload["total_biaya_estimasi"] <= 350000
            assert ok_payload["jumlah_item_indikasi_umkm"] >= 1
            assert ok_payload["nodes_expanded"] >= 1

            low_res = await client.call_tool(
                "optimasi_paket_wisata",
                {"anggaran_rupiah": 1000, "kabupaten": "Toba", "wajib_umkm": True},
            )
            assert low_res.is_error is False
            low_payload = _extract_payload(low_res)
            assert low_payload["status"] == "infeasible"
            assert low_payload["biaya_minimum_layak"] > 1000

            neg_res = await client.call_tool(
                "optimasi_paket_wisata",
                {"anggaran_rupiah": -5000, "kabupaten": "Toba"},
                raise_on_error=False,
            )
            assert neg_res.is_error is True

    asyncio.run(_run())


def test_hitung_rute_optimal_astar_ucs_normalization_and_tool_error(
    isolated_db: Path,
) -> None:
    """Memastikan rute M1 bekerja via A*/UCS, normalisasi spasi, dan ToolError simpul invalid."""

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            for algo in ("astar", "ucs"):
                res = await client.call_tool(
                    "hitung_rute_optimal",
                    {
                        "titik_awal": "Balige",
                        "daftar_tujuan": ["Muara", "Parapat"],
                        "algoritma": algo,
                    },
                )
                assert res.is_error is False
                payload = _extract_payload(res)
                assert payload["status"] == "ok"
                assert payload["lintasan"] == ["Balige", "Muara", "Parapat"]
                assert payload["total_jarak_km"] == pytest.approx(50.0)

            norm_res = await client.call_tool(
                "hitung_rute_optimal",
                {
                    "titik_awal": "balige",
                    "daftar_tujuan": ["bukit pahoda"],
                },
            )
            assert norm_res.is_error is False
            assert "Bukit_Pahoda" in _extract_payload(norm_res)["lintasan"]

            err_res = await client.call_tool(
                "hitung_rute_optimal",
                {
                    "titik_awal": "Balige Utara",
                    "daftar_tujuan": ["Muara", "Parapat"],
                },
                raise_on_error=False,
            )
            assert err_res.is_error is True
            err_text = err_res.content[0].text
            assert "Balige" in err_text and "Parapat" in err_text

            tight_res = await client.call_tool(
                "hitung_rute_optimal",
                {
                    "titik_awal": "Balige",
                    "daftar_tujuan": ["Parapat"],
                    "batas_jarak_km": 10.0,
                },
            )
            assert tight_res.is_error is False
            assert _extract_payload(tight_res)["status"] == "infeasible"

    asyncio.run(_run())


def test_mcp_stdio_subprocess_raw_jsonrpc_wire_clean(isolated_db: Path) -> None:
    """Memastikan komunikasi JSON-RPC 2.0 stdio nyata bebas polusi stdout dan tepat di 3 kanal."""
    summary = capture_jsonrpc_session(db_path=isolated_db, write_files=False)
    assert summary["returncode"] == 0
    assert summary["frame_count"] == 15
    assert set(summary["tool_names"]) == {
        "cek_detail_lokasi",
        "cari_katalog_wisata",
        "optimasi_paket_wisata",
        "hitung_rute_optimal",
    }

    by_id = {
        frame["payload"]["id"]: frame["payload"]
        for frame in summary["frames"]
        if frame["direction"] == "S>C" and "id" in frame["payload"]
    }
    assert by_id[3]["result"]["isError"] is False
    assert by_id[4]["result"]["isError"] is False
    assert by_id[5]["result"]["isError"] is True
    assert by_id[6]["result"]["isError"] is False
    assert by_id[7]["error"]["code"] == -32601


def test_package_unknown_upper_price_is_not_a_budget_guarantee(isolated_db):
    with sqlite3.connect(isolated_db) as conn:
        conn.execute("UPDATE places SET harga_max = NULL WHERE record_type = 'accommodation'")

    async def check():
        async with fastmcp.Client(mcp) as client:
            args = {"anggaran_rupiah": 350000, "kabupaten": "Toba"}
            for basis, status in [("min", "ok"), ("max", "infeasible")]:
                result = await client.call_tool("optimasi_paket_wisata", {**args, "basis_harga": basis})
                payload = _extract_payload(result)
                assert payload["status"] == status
                if basis == "min":
                    assert payload["total_batas_atas_maks"] is None

    asyncio.run(check())
