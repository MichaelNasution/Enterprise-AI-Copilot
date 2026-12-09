"""Unit test integritas pembangunan basis data operasional SQLite (Fase 1 Milestone 4)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.build_operational_db import (
    EXPECTED_TOTAL_RECORDS,
    EXPECTED_TYPE_COUNTS,
    build_operational_db,
)


def _connect_ro(db_path: Path) -> sqlite3.Connection:
    """Buka koneksi SQLite dalam mode hanya-baca dan kembalikan row berbentuk dict."""
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def test_build_operational_db_exact_counts_and_idempotency(tmp_path: Path) -> None:
    """Memastikan pembangunan DB tepat menghasilkan 404 record dan idempoten saat diulang."""
    db_path = tmp_path / "toba_operational.db"
    first = build_operational_db(db_path=db_path)
    second = build_operational_db(db_path=db_path)

    assert first["total_records"] == EXPECTED_TOTAL_RECORDS == 404
    assert second["total_records"] == EXPECTED_TOTAL_RECORDS == 404
    assert first["counts_by_type"] == EXPECTED_TYPE_COUNTS
    assert second["counts_by_type"] == EXPECTED_TYPE_COUNTS
    assert len(first["source_jsonl_sha256"]) == 64
    assert first["source_jsonl_sha256"] == second["source_jsonl_sha256"]


def test_reference_records_lumban_bulbul_and_bukit_pahoda(tmp_path: Path) -> None:
    """Memastikan record acuan demo (Lumban Bul-bul dan Bukit Pahoda) tersimpan presisi."""
    db_path = tmp_path / "toba_operational.db"
    build_operational_db(db_path=db_path)

    conn = _connect_ro(db_path)
    try:
        lumban = conn.execute(
            "SELECT * FROM places WHERE record_id = ?", ("9730123eaff5fd42d751",)
        ).fetchone()
        assert lumban is not None
        assert lumban["title"] == "Pantai Pasir Putih Lumban Bul-bul Balige"
        assert lumban["record_type"] == "attraction"
        assert lumban["source_sheet"] == "wisata-metadata"
        assert lumban["harga_min"] == 5000
        assert lumban["harga_max"] == 10000
        assert lumban["is_gratis"] == 0
        assert lumban["operational_hour"] == "07.00 - 21.30"
        assert lumban["status"] == "beroperasi"
        assert lumban["kabupaten"] == "Toba"

        pahoda = conn.execute(
            "SELECT * FROM places WHERE record_id = ?", ("76bad4392165d9c922c3",)
        ).fetchone()
        assert pahoda is not None
        assert pahoda["title"] == "Bukit Pahoda"
        assert pahoda["record_type"] == "attraction"
        assert pahoda["source_sheet"] == "wisata-metadata"
        assert pahoda["harga_min"] == 0
        assert pahoda["harga_max"] == 0
        assert pahoda["is_gratis"] == 1
        assert pahoda["entry_fee_raw"] == "Gratis"
        assert pahoda["operational_hour"] == "05.00 - 17.00"
        assert pahoda["status"] == "beroperasi"
    finally:
        conn.close()


def test_null_prices_preserved_never_coerced_to_zero_or_gratis(tmp_path: Path) -> None:
    """Memastikan harga kosong tetap SQL NULL dan tidak pernah berubah menjadi nol atau gratis."""
    db_path = tmp_path / "toba_operational.db"
    summary = build_operational_db(db_path=db_path)

    assert summary["price_buckets"] == {
        "priced_positive": 207,
        "gratis_zero": 82,
        "null_unknown": 115,
    }

    conn = _connect_ro(db_path)
    try:
        for rec_id in ("fd83f3981d67ad61dc36", "b47d843758c7bf9e3e4c"):
            row = conn.execute(
                "SELECT harga_min, harga_max, is_gratis FROM places WHERE record_id = ?",
                (rec_id,),
            ).fetchone()
            assert row is not None
            assert row["harga_min"] is None
            assert row["harga_max"] is None
            assert row["is_gratis"] == 0
    finally:
        conn.close()


def test_duplicate_titles_preserved_by_unique_record_id(tmp_path: Path) -> None:
    """Memastikan judul yang sama pada dua sheet berbeda tetap tersimpan terpisah berdasarkan ID."""
    db_path = tmp_path / "toba_operational.db"
    build_operational_db(db_path=db_path)

    conn = _connect_ro(db_path)
    try:
        rows = conn.execute(
            "SELECT record_id, source_sheet FROM places WHERE title_norm = ? ORDER BY record_id",
            ("bukit pahoda",),
        ).fetchall()
        assert {(r["record_id"], r["source_sheet"]) for r in rows} == {
            ("76bad4392165d9c922c3", "wisata-metadata"),
            ("1a8bb6c088d16e32bf38", "waktu operasional destinasi"),
        }
    finally:
        conn.close()


def test_umkm_indication_rules_and_toba_solver_feasibility(tmp_path: Path) -> None:
    """Memastikan aturan indikasi UMKM deterministik dan domain Toba layak untuk solver M2."""
    db_path = tmp_path / "toba_operational.db"
    build_operational_db(db_path=db_path)

    conn = _connect_ro(db_path)
    try:
        for rec_id in ("e61826ba2fa75e3fe245", "3d715b47b25572e484db", "b47d843758c7bf9e3e4c"):
            row = conn.execute(
                "SELECT is_umkm, umkm_basis FROM places WHERE record_id = ?", (rec_id,)
            ).fetchone()
            assert row is not None
            assert row["is_umkm"] == 1
            assert row["umkm_basis"].startswith("indikasi_umkm:")

        labersa = conn.execute(
            "SELECT is_umkm, umkm_basis FROM places WHERE record_id = ?",
            ("08a3ab386dbb513ec538",),
        ).fetchone()
        assert labersa is not None
        assert labersa["is_umkm"] == 0

        accom_count = conn.execute(
            "SELECT COUNT(*) FROM places WHERE record_type = 'accommodation' AND kabupaten = 'Toba' AND harga_min IS NOT NULL"
        ).fetchone()[0]
        resto_count = conn.execute(
            "SELECT COUNT(*) FROM places WHERE record_type = 'restaurant' AND kabupaten = 'Toba' AND harga_min IS NOT NULL"
        ).fetchone()[0]
        attr_umkm_count = conn.execute(
            "SELECT COUNT(*) FROM places WHERE record_type = 'attraction' AND kabupaten = 'Toba' AND harga_min IS NOT NULL AND is_umkm = 1"
        ).fetchone()[0]
        attr_main_count = conn.execute(
            "SELECT COUNT(*) FROM places WHERE record_type = 'attraction' AND kabupaten = 'Toba' AND harga_min IS NOT NULL AND is_umkm = 0"
        ).fetchone()[0]

        assert accom_count >= 1
        assert resto_count >= 1
        assert attr_umkm_count >= 1
        assert attr_main_count >= 1
    finally:
        conn.close()


def test_readonly_connection_blocks_writes(tmp_path: Path) -> None:
    """Memastikan mode hanya-baca SQLite menolak operasi tulis atau hapus."""
    db_path = tmp_path / "toba_operational.db"
    build_operational_db(db_path=db_path)

    conn = _connect_ro(db_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM places")
    finally:
        conn.close()


def test_failed_rebuild_preserves_published_database(tmp_path):
    db = tmp_path / "catalog.db"
    build_operational_db(db_path=db)
    previous = db.read_bytes()
    incomplete = tmp_path / "empty.jsonl"
    incomplete.write_text("", encoding="utf-8")
    with pytest.raises(AssertionError, match="404"):
        build_operational_db(incomplete, db)
    assert db.read_bytes() == previous
