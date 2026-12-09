"""Pembangun basis data operasional SQLite deterministik untuk Toba Copilot (Fase 1 Milestone 4)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_JSONL = ROOT_DIR / "data" / "corpus" / "hackathon_tourism_clean.jsonl"
DEFAULT_DB_PATH = ROOT_DIR / "data" / "toba_operational.db"

EXPECTED_TOTAL_RECORDS = 404
EXPECTED_TYPE_COUNTS: dict[str, int] = {
    "attraction": 152,
    "restaurant": 148,
    "destination_operations": 40,
    "accommodation": 36,
    "transport": 16,
    "local_food": 12,
}

SNAPSHOT_DISCLAIMER = (
    "Data tarif, jam operasional, rating, dan status merupakan snapshot dari dataset "
    "Del AI Hackathon pariwisata Danau Toba, bukan koneksi real-time ke pengelola destinasi."
)
UMKM_DISCLAIMER = (
    "Label is_umkm merupakan indikasi berbasis kategori dan kata kunci dataset "
    "(kolom umkm_basis), bukan verifikasi pendaftaran resmi Dinas Koperasi/UMKM."
)

_LARGE_VENUE_RE = re.compile(
    r"\b(hotel\s+resor|resor|resort|convention|hotel\s+bintang|oyo|kfc|mcd|starbucks)\b"
)
_ACCOMMODATION_UMKM_RE = re.compile(
    r"\b(homestay|guest\s*house|pondok|rumah\s+wisata|penginapan|losmen|inn)\b"
)
_RESTAURANT_UMKM_RE = re.compile(
    r"\b(warung|warunk|kedai|lapo|rumah\s+makan|rm|bpk|bakso|mie|soto|sop|warkop|kopi|coffee|kafe|cafe)\b"
)
_ATTRACTION_UMKM_RE = re.compile(
    r"\b(desa\s+wisata|kampung|ulos|tenun|kerajinan|umkm|galeri|sanggar|agro|rumah\s+bolon|rumah\s+pohon|museum)\b"
)
_TRANSPORT_UMKM_RE = re.compile(
    r"\b(koperasi|angkot|bentor|becak|ojek|kapal\s+rakyat)\b"
)
_GRATIS_RE = re.compile(r"\b(gratis|free)\b", re.IGNORECASE)


def normalize_text(value: str) -> str:
    """Normalisasi teks untuk pencarian judul yang konsisten tanpa sensitivitas tanda baca."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", value.lower())
    return " ".join(cleaned.split())


def _clean_str(value: Any) -> str | None:
    """Bersihkan nilai string dan pertahankan nilai kosong/placeholder sebagai None."""
    if value is None:
        return None
    text = " ".join(str(value).strip().split())
    if not text or text.lower() in {"nan", "none", "null", "-"}:
        return None
    return text


def _clean_int(value: Any) -> int | None:
    """Konversi nilai numerik menjadi int dengan tetap mempertahankan None sebagai NULL."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        return int(round(float(stripped)))
    return int(round(float(value)))


def _clean_float(value: Any) -> float | None:
    """Konversi nilai numerik menjadi float dengan tetap mempertahankan None sebagai NULL."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        return float(stripped)
    return float(value)


def extract_price_raw(attributes: dict[str, Any]) -> str | None:
    """Ambil teks tarif mentah pertama yang tersedia dari atribut sumber."""
    for key in ("entry_fee", "price_per_head", "price", "ticket_prices"):
        cleaned = _clean_str(attributes.get(key))
        if cleaned is not None:
            return cleaned
    return None


def is_explicit_gratis(
    harga_min: int | None,
    harga_max: int | None,
    price_raw: str | None,
) -> int:
    """Tandai gratis (1) hanya jika biaya bernilai nol dan sumber eksplisit menyebut gratis."""
    if harga_min != 0 or harga_max not in (0, None) or not price_raw:
        return 0
    return 1 if _GRATIS_RE.search(price_raw) else 0


def classify_umkm_indication(
    record_type: str,
    title: str,
    place_type: str | None,
    description: str | None,
) -> tuple[int, str]:
    """Klasifikasi indikasi UMKM secara deterministik dan transparan beserta dasarnya."""
    title_l = title.lower()
    ptype_l = (place_type or "").strip().lower()
    desc_l = (description or "").lower()

    if record_type == "local_food":
        return 1, "indikasi_umkm:kategori(kuliner_lokal)"

    if record_type == "accommodation":
        if _LARGE_VENUE_RE.search(title_l) or _LARGE_VENUE_RE.search(ptype_l):
            return 0, "bukan_indikasi_umkm:skala_hotel_resor_atau_jaringan"
        if ptype_l in {"guest house", "rumah wisata", "pondok", "homestay"}:
            return 1, f"indikasi_umkm:place_type({ptype_l})"
        match = _ACCOMMODATION_UMKM_RE.search(title_l)
        if match:
            return 1, f"indikasi_umkm:kata_kunci_judul({match.group(1)})"
        return 0, "bukan_indikasi_umkm_atau_belum_teridentifikasi"

    if record_type == "restaurant":
        if _LARGE_VENUE_RE.search(title_l) or _LARGE_VENUE_RE.search(ptype_l):
            return 0, "bukan_indikasi_umkm:skala_hotel_resor_atau_jaringan"
        match = _RESTAURANT_UMKM_RE.search(title_l)
        if match:
            return 1, f"indikasi_umkm:kata_kunci_judul({match.group(1)})"
        return 0, "bukan_indikasi_umkm_atau_belum_teridentifikasi"

    if record_type == "attraction":
        match = _ATTRACTION_UMKM_RE.search(title_l) or _ATTRACTION_UMKM_RE.search(desc_l)
        if match:
            return 1, f"indikasi_umkm:kata_kunci_komunitas({match.group(1)})"
        if ptype_l == "wisata budaya / sejarah":
            return 1, "indikasi_umkm:place_type(wisata budaya / sejarah)"
        return 0, "bukan_indikasi_umkm_atau_belum_teridentifikasi"

    if record_type == "transport":
        match = _TRANSPORT_UMKM_RE.search(title_l) or _TRANSPORT_UMKM_RE.search(desc_l)
        if match:
            return 1, f"indikasi_umkm:transportasi_lokal({match.group(1)})"
        return 0, "bukan_indikasi_umkm_atau_belum_teridentifikasi"

    return 0, "bukan_indikasi_umkm_atau_belum_teridentifikasi"


def _combine_text_fields(*values: Any) -> str | None:
    """Gabungkan beberapa kolom teks non-kosong dengan pemisah vertikal tanpa duplikasi."""
    parts: list[str] = []
    for val in values:
        cleaned = _clean_str(val)
        if cleaned and cleaned not in parts:
            parts.append(cleaned)
    return " | ".join(parts) if parts else None


def parse_record(raw: dict[str, Any]) -> dict[str, Any]:
    """Ubah satu baris JSONL bersih menjadi baris terstruktur untuk tabel places."""
    attrs: dict[str, Any] = raw.get("attributes") or {}
    record_id = _clean_str(raw.get("record_id"))
    record_type = _clean_str(raw.get("record_type"))
    title = _clean_str(raw.get("title"))
    if not record_id or not record_type or not title:
        raise ValueError(f"Record kehilangan kolom wajib (record_id/record_type/title): {raw}")

    place_type = _clean_str(attrs.get("place_type"))
    address = _clean_str(attrs.get("address") or attrs.get("alamat") or attrs.get("lokasi"))
    operational_hour = _clean_str(
        attrs.get("operational_hour")
        or attrs.get("waktu_operasional")
        or attrs.get("opening_hours")
    )
    if operational_hour is None:
        check_in = _clean_str(attrs.get("check_in"))
        if check_in is not None:
            operational_hour = f"Check-in: {check_in}"

    entry_fee_raw = extract_price_raw(attrs)
    harga_min = _clean_int(raw.get("harga_min"))
    harga_max = _clean_int(raw.get("harga_max"))
    is_gratis = is_explicit_gratis(harga_min, harga_max, entry_fee_raw)

    fasilitas = _combine_text_fields(
        attrs.get("fasilitas"),
        attrs.get("fasilitas_umum"),
        attrs.get("fasilitas_penunjang"),
    )
    recommend_menu = _clean_str(attrs.get("recommend_menu"))
    transport_direction = _clean_str(attrs.get("direction"))
    description = _combine_text_fields(
        attrs.get("jenis_mobil"),
        attrs.get("description"),
        attrs.get("detail_deskripsi"),
        attrs.get("deskripsi"),
        attrs.get("historical_cultural_background"),
    )
    is_umkm, umkm_basis = classify_umkm_indication(
        record_type=record_type,
        title=title,
        place_type=place_type,
        description=description,
    )

    return {
        "record_id": record_id,
        "record_type": record_type,
        "title": title,
        "title_norm": normalize_text(title),
        "source_file": _clean_str(raw.get("source_file")) or "dataset_hackathon_tourism.xlsx",
        "source_sheet": _clean_str(raw.get("source_sheet")) or "unknown",
        "place_type": place_type,
        "kabupaten": _clean_str(raw.get("kabupaten")),
        "address": address,
        "operational_hour": operational_hour,
        "entry_fee_raw": entry_fee_raw,
        "harga_min": harga_min,
        "harga_max": harga_max,
        "is_gratis": is_gratis,
        "rating": _clean_float(raw.get("rating")),
        "status": _clean_str(raw.get("status")),
        "lat": _clean_float(raw.get("lat")),
        "lon": _clean_float(raw.get("lon")),
        "fasilitas": fasilitas,
        "recommend_menu": recommend_menu,
        "transport_direction": transport_direction,
        "description": description,
        "is_umkm": is_umkm,
        "umkm_basis": umkm_basis,
        "attributes_json": json.dumps(attrs, ensure_ascii=False, sort_keys=True),
    }


def _create_schema(conn: sqlite3.Connection) -> None:
    """Buat tabel places, indeks pencarian, dan tabel dataset_meta."""
    conn.executescript(
        """
        CREATE TABLE places (
            record_id TEXT PRIMARY KEY,
            record_type TEXT NOT NULL,
            title TEXT NOT NULL,
            title_norm TEXT NOT NULL,
            source_file TEXT NOT NULL,
            source_sheet TEXT NOT NULL,
            place_type TEXT,
            kabupaten TEXT,
            address TEXT,
            operational_hour TEXT,
            entry_fee_raw TEXT,
            harga_min INTEGER,
            harga_max INTEGER,
            is_gratis INTEGER NOT NULL,
            rating REAL,
            status TEXT,
            lat REAL,
            lon REAL,
            fasilitas TEXT,
            recommend_menu TEXT,
            transport_direction TEXT,
            description TEXT,
            is_umkm INTEGER NOT NULL,
            umkm_basis TEXT NOT NULL,
            attributes_json TEXT NOT NULL
        );

        CREATE INDEX idx_places_type_kab ON places(record_type, kabupaten);
        CREATE INDEX idx_places_title_norm ON places(title_norm);
        CREATE INDEX idx_places_umkm ON places(record_type, kabupaten, is_umkm);

        CREATE TABLE dataset_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )


def verify_operational_db(
    db_path: Path = DEFAULT_DB_PATH,
    verify_expected_counts: bool = True,
) -> dict[str, Any]:
    """Periksa integritas basis data operasional dalam mode hanya-baca."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Basis data operasional tidak ditemukan: {resolved}")

    conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True)
    try:
        total_records = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
        type_rows = conn.execute(
            "SELECT record_type, COUNT(*) FROM places GROUP BY record_type"
        ).fetchall()
        counts_by_type = {row[0]: int(row[1]) for row in type_rows}

        if verify_expected_counts:
            if total_records != EXPECTED_TOTAL_RECORDS:
                raise AssertionError(
                    f"Total record diharapkan {EXPECTED_TOTAL_RECORDS}, didapat {total_records}"
                )
            if counts_by_type != EXPECTED_TYPE_COUNTS:
                raise AssertionError(
                    f"Distribusi record_type tidak sesuai: {counts_by_type} != {EXPECTED_TYPE_COUNTS}"
                )

        null_marked_gratis = conn.execute(
            "SELECT COUNT(*) FROM places WHERE harga_min IS NULL AND is_gratis = 1"
        ).fetchone()[0]
        if null_marked_gratis != 0:
            raise AssertionError(
                f"Ditemukan {null_marked_gratis} record NULL yang ditandai gratis"
            )

        invalid_gratis = conn.execute(
            "SELECT COUNT(*) FROM places WHERE is_gratis = 1 AND (harga_min IS NULL OR harga_min != 0)"
        ).fetchone()[0]
        if invalid_gratis != 0:
            raise AssertionError(
                f"Ditemukan {invalid_gratis} record is_gratis=1 dengan harga_min != 0"
            )

        priced_positive = conn.execute(
            "SELECT COUNT(*) FROM places WHERE harga_min IS NOT NULL AND harga_min > 0"
        ).fetchone()[0]
        gratis_zero = conn.execute(
            "SELECT COUNT(*) FROM places WHERE is_gratis = 1"
        ).fetchone()[0]
        null_unknown = conn.execute(
            "SELECT COUNT(*) FROM places WHERE harga_min IS NULL"
        ).fetchone()[0]
        umkm_indicated_count = conn.execute(
            "SELECT COUNT(*) FROM places WHERE is_umkm = 1"
        ).fetchone()[0]

        meta = dict(conn.execute("SELECT key, value FROM dataset_meta").fetchall())
        required_meta = {
            "source_jsonl",
            "source_jsonl_sha256",
            "total_records",
            "imported_at_utc",
            "snapshot_disclaimer",
            "umkm_disclaimer",
        }
        missing_meta = required_meta - meta.keys()
        if missing_meta:
            raise AssertionError(f"Metadata dataset_meta tidak lengkap: hilang {missing_meta}")

        return {
            "db_path": str(resolved),
            "total_records": int(total_records),
            "counts_by_type": counts_by_type,
            "price_buckets": {
                "priced_positive": int(priced_positive),
                "gratis_zero": int(gratis_zero),
                "null_unknown": int(null_unknown),
            },
            "umkm_indicated_count": int(umkm_indicated_count),
            "source_jsonl_sha256": meta["source_jsonl_sha256"],
            "imported_at_utc": meta["imported_at_utc"],
        }
    finally:
        conn.close()


def build_operational_db(
    source_jsonl: Path = DEFAULT_SOURCE_JSONL,
    db_path: Path = DEFAULT_DB_PATH,
    verify_expected_counts: bool = True,
) -> dict[str, Any]:
    """Bangun ulang SQLite operasional secara atomik dan deterministik dari JSONL bersih."""
    source_path = source_jsonl.resolve()
    if not source_path.exists():
        raise FileNotFoundError(f"Sumber JSONL bersih tidak ditemukan: {source_path}")

    raw_bytes = source_path.read_bytes()
    source_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    lines = [line for line in raw_bytes.decode("utf-8").splitlines() if line.strip()]
    parsed_rows = [parse_record(json.loads(line)) for line in lines]

    target_path = db_path.resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    counts_by_type = dict(Counter(row["record_type"] for row in parsed_rows))
    price_buckets = {
        "priced_positive": sum(
            1 for row in parsed_rows if row["harga_min"] is not None and row["harga_min"] > 0
        ),
        "gratis_zero": sum(1 for row in parsed_rows if row["is_gratis"] == 1),
        "null_unknown": sum(1 for row in parsed_rows if row["harga_min"] is None),
    }
    umkm_count = sum(1 for row in parsed_rows if row["is_umkm"] == 1)
    imported_at_utc = datetime.now(timezone.utc).isoformat()

    with tempfile.NamedTemporaryFile(dir=target_path.parent, delete=False) as staged:
        tmp_path = Path(staged.name)
    try:
        conn = sqlite3.connect(tmp_path)
        try:
            _populate_database(conn, parsed_rows, [
                ("source_jsonl", str(source_jsonl)),
                ("source_jsonl_sha256", source_sha256),
                ("total_records", str(len(parsed_rows))),
                ("imported_at_utc", imported_at_utc),
                ("snapshot_disclaimer", SNAPSHOT_DISCLAIMER),
                ("umkm_disclaimer", UMKM_DISCLAIMER),
                ("counts_by_type_json", json.dumps(counts_by_type, ensure_ascii=False, sort_keys=True)),
                ("counts_by_price_bucket_json", json.dumps(price_buckets, ensure_ascii=False, sort_keys=True)),
                ("umkm_indicated_count", str(umkm_count)),
            ])
        finally:
            conn.close()
        summary = verify_operational_db(tmp_path, verify_expected_counts=verify_expected_counts)
        os.replace(tmp_path, target_path)
        summary["db_path"] = str(target_path)
        return summary
    finally:
        tmp_path.unlink(missing_ok=True)


def _populate_database(
    conn: sqlite3.Connection,
    parsed_rows: list[dict[str, Any]],
    meta_rows: list[tuple[str, str]],
) -> None:
    with conn:
        _create_schema(conn)
        conn.executemany(
            """
            INSERT INTO places (
                record_id, record_type, title, title_norm, source_file, source_sheet,
                place_type, kabupaten, address, operational_hour, entry_fee_raw,
                harga_min, harga_max, is_gratis, rating, status, lat, lon,
                fasilitas, recommend_menu, transport_direction, description,
                is_umkm, umkm_basis, attributes_json
            ) VALUES (
                :record_id, :record_type, :title, :title_norm, :source_file, :source_sheet,
                :place_type, :kabupaten, :address, :operational_hour, :entry_fee_raw,
                :harga_min, :harga_max, :is_gratis, :rating, :status, :lat, :lon,
                :fasilitas, :recommend_menu, :transport_direction, :description,
                :is_umkm, :umkm_basis, :attributes_json
            )
            """,
            parsed_rows,
        )
        conn.executemany("INSERT INTO dataset_meta (key, value) VALUES (?, ?)", meta_rows)


if __name__ == "__main__":
    summary = build_operational_db()
    print("=" * 65)
    print("Basis data operasional SQLite Toba Copilot berhasil dibangun:")
    print(f"  Lokasi       : {summary['db_path']}")
    print(f"  Total record : {summary['total_records']}")
    print(f"  Per kategori : {summary['counts_by_type']}")
    print(f"  Bucket harga : {summary['price_buckets']}")
    print(f"  Indikasi UMKM: {summary['umkm_indicated_count']}")
    print(f"  SHA-256 JSONL: {summary['source_jsonl_sha256'][:16]}...")
    print("=" * 65)
