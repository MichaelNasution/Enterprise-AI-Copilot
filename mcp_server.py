"""Server alat bisnis FastMCP untuk Toba Copilot (Deliverable #1 Milestone 4)."""

from __future__ import annotations

import difflib
import logging
import math
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Annotated, Any, Literal, Optional

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from search import (  # noqa: E402
    a_star_search,
    build_toba_graph,
    reconstruct_path_str,
    uniform_cost_search,
)
from solver import ItemWisata, TobaCSPSolver  # noqa: E402
from src.build_operational_db import (  # noqa: E402
    DEFAULT_DB_PATH,
    SNAPSHOT_DISCLAIMER,
    UMKM_DISCLAIMER,
    normalize_text,
)
from src.route_graph import (  # noqa: E402
    RouteNodeMeta,
    build_segments_and_provenance,
    compare_route_algorithms,
    get_graph_for_mode,
    resolve_node_alias,
)

# Pastikan seluruh log diarahkan ke stderr agar stdout tetap khusus untuk JSON-RPC 2.0.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING, force=True)
logger = logging.getLogger("toba.mcp_server")

CategoryLiteral = Literal[
    "attraction",
    "accommodation",
    "restaurant",
    "transport",
    "local_food",
    "destination_operations",
]

_SHEET_PRIORITY: dict[str, int] = {
    "wisata-metadata": 0,
    "hotel-metadata": 0,
    "resto-metadata": 0,
    "transportasi": 0,
    "kuliner": 0,
    "Attractions Info": 1,
    "waktu operasional destinasi": 2,
}

mcp = FastMCP(name="Toba-Copilot-Operational-MCP")


def _get_db_path() -> Path:
    """Ambil jalur basis data operasional dari environment atau lokasi bawaan."""
    configured = os.environ.get("TOBA_OPERATIONAL_DB", "").strip()
    return Path(configured) if configured else DEFAULT_DB_PATH


def _connect_ro() -> sqlite3.Connection:
    """Buka koneksi SQLite operasional dalam mode hanya-baca (least privilege)."""
    resolved = _get_db_path().resolve()
    if not resolved.exists():
        raise ToolError(
            f"Basis data operasional tidak ditemukan di '{resolved}'. "
            "Jalankan 'uv run python -m src.build_operational_db' terlebih dahulu."
        )
    try:
        conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as exc:
        raise ToolError(f"Gagal membuka basis data operasional: {exc}") from exc


def _format_rupiah(amount: int) -> str:
    """Format bilangan bulat Rupiah dengan pemisah ribuan titik."""
    return f"Rp{amount:,}".replace(",", ".")


def _format_price_summary(
    harga_min: int | None,
    harga_max: int | None,
    is_gratis: int,
    entry_fee_raw: str | None,
) -> str:
    """Susun ringkasan tarif yang jujur terhadap nilai gratis vs data kosong (NULL)."""
    if is_gratis == 1:
        return "Gratis (Rp0)"
    if harga_min is not None:
        if harga_max is None or harga_max == harga_min:
            return _format_rupiah(harga_min)
        return f"{_format_rupiah(harga_min)} - {_format_rupiah(harga_max)}"
    if entry_fee_raw:
        return f"{entry_fee_raw} (nilai numerik tidak terurai di dataset)"
    return "tidak tercatat di dataset"


def _load_dataset_meta(conn: sqlite3.Connection) -> dict[str, str]:
    """Ambil metadata provenance dan disclaimer dari tabel dataset_meta."""
    rows = dict(conn.execute("SELECT key, value FROM dataset_meta").fetchall())
    return {
        "imported_at_utc": rows.get("imported_at_utc", ""),
        "snapshot_disclaimer": rows.get("snapshot_disclaimer", SNAPSHOT_DISCLAIMER),
        "umkm_disclaimer": rows.get("umkm_disclaimer", UMKM_DISCLAIMER),
    }


def _serialize_place_row(row: sqlite3.Row) -> dict[str, Any]:
    """Konversi satu baris SQLite places menjadi kamus JSON terstruktur dan ringkas."""
    return {
        "record_id": row["record_id"],
        "nama": row["title"],
        "kategori": row["record_type"],
        "place_type": row["place_type"],
        "kabupaten": row["kabupaten"],
        "alamat": row["address"],
        "jam_operasional": row["operational_hour"],
        "tarif_ringkas": _format_price_summary(
            row["harga_min"],
            row["harga_max"],
            row["is_gratis"],
            row["entry_fee_raw"],
        ),
        "entry_fee_raw": row["entry_fee_raw"],
        "harga_min": row["harga_min"],
        "harga_max": row["harga_max"],
        "is_gratis": row["is_gratis"],
        "rating": row["rating"],
        "status_operasional": row["status"],
        "lat": row["lat"],
        "lon": row["lon"],
        "fasilitas": row["fasilitas"],
        "menu_rekomendasi": row["recommend_menu"],
        "rute_transport": row["transport_direction"],
        "deskripsi": row["description"],
        "is_umkm_indikasi": bool(row["is_umkm"]),
        "umkm_basis": row["umkm_basis"],
        "source_file": row["source_file"],
        "source_sheet": row["source_sheet"],
    }


def _row_richness_key(row: sqlite3.Row) -> tuple[Any, ...]:
    """Kunci urutan deterministik untuk memilih sheet utama bila satu judul muncul ganda."""
    sheet_prio = _SHEET_PRIORITY.get(row["source_sheet"], 5)
    return (
        sheet_prio,
        0 if row["harga_min"] is not None else 1,
        0 if row["rating"] is not None else 1,
        0 if row["operational_hour"] is not None else 1,
        0 if row["address"] is not None else 1,
        row["record_id"],
    )


def _resolve_graph_node(
    raw_name: str,
    valid_nodes: list[str],
    node_meta: dict[str, RouteNodeMeta] | None = None,
) -> str:
    """Cocokkan nama simpul graf rute Toba secara aman atau lempar ToolError informatif."""
    cleaned = (raw_name or "").strip()
    if not cleaned:
        raise ToolError(
            "Nama simpul graf rute tidak boleh kosong. "
            f"Simpul yang tersedia: {', '.join(valid_nodes)}."
        )
    matched = resolve_node_alias(cleaned, valid_nodes, node_meta)
    if matched is not None:
        return matched
    raise ToolError(
        f"Simpul '{cleaned}' tidak ditemukan pada graf rute Toba. "
        f"Simpul yang tersedia: {', '.join(valid_nodes)}. Gunakan nama simpul resmi tersebut."
    )


@mcp.tool()
def cek_detail_lokasi(
    nama_atau_id: Annotated[
        str,
        Field(
            description=(
                "Nama destinasi, hotel, restoran, transportasi, kuliner, atau record_id "
                "(1-120 karakter), mis. 'Pantai Pasir Putih Lumban Bul-bul Balige' atau 'Bukit Pahoda'."
            )
        ),
    ],
    kategori: Annotated[
        Optional[CategoryLiteral],
        Field(default=None, description="Filter opsional kategori lokasi."),
    ] = None,
) -> dict[str, Any]:
    """Cek detail tarif, jam operasional, rating, fasilitas, dan asal data suatu lokasi."""
    query = (nama_atau_id or "").strip()
    if not query or len(query) > 120:
        raise ToolError(
            "Parameter nama_atau_id wajib diisi (1-120 karakter), "
            "contoh: 'Pantai Pasir Putih Lumban Bul-bul Balige' atau 'Bukit Pahoda'."
        )

    norm_query = normalize_text(query)
    if not norm_query:
        raise ToolError(
            "Parameter nama_atau_id harus mengandung huruf atau angka yang valid, "
            "contoh: 'Bukit Pahoda'."
        )

    conn = _connect_ro()
    try:
        meta = _load_dataset_meta(conn)
        cat_clause = " AND record_type = ?" if kategori is not None else ""
        cat_params: list[Any] = [kategori] if kategori is not None else []

        # 1. Pencocokan record_id persis
        rows = conn.execute(
            f"SELECT * FROM places WHERE record_id = ?{cat_clause}",
            [query, *cat_params],
        ).fetchall()

        # 2. Pencocokan title_norm persis
        if not rows:
            rows = conn.execute(
                f"SELECT * FROM places WHERE title_norm = ?{cat_clause}",
                [norm_query, *cat_params],
            ).fetchall()

        # 3. Pencocokan substring pada title_norm
        if not rows:
            rows = conn.execute(
                f"SELECT * FROM places WHERE title_norm LIKE ?{cat_clause}",
                [f"%{norm_query}%", *cat_params],
            ).fetchall()

        # 4. Pencocokan semua token (panjang >= 2) untuk nama ringkas seperti 'Pantai Lumban Bul-bul'
        if not rows:
            tokens = [tok for tok in norm_query.split() if len(tok) >= 2]
            if len(tokens) >= 2:
                token_clauses = " AND ".join("title_norm LIKE ?" for _ in tokens)
                token_params = [f"%{tok}%" for tok in tokens]
                rows = conn.execute(
                    f"SELECT * FROM places WHERE {token_clauses}{cat_clause}",
                    [*token_params, *cat_params],
                ).fetchall()

        if not rows:
            title_rows = conn.execute(
                "SELECT DISTINCT title FROM places WHERE 1=1" + cat_clause,
                cat_params,
            ).fetchall()
            all_titles = [r["title"] for r in title_rows]
            suggestions = difflib.get_close_matches(query, all_titles, n=3, cutoff=0.45)
            hint = f" Saran terdekat: {', '.join(suggestions)}." if suggestions else ""
            raise ToolError(
                f"Lokasi '{query}' tidak ditemukan di katalog operasional.{hint} "
                "Gunakan cari_katalog_wisata untuk menelusuri daftar lokasi per kategori."
            )

        grouped: dict[str, list[sqlite3.Row]] = {}
        for row in rows:
            grouped.setdefault(row["title_norm"], []).append(row)

        if len(grouped) == 1:
            group_rows = sorted(next(iter(grouped.values())), key=_row_richness_key)
            primary = group_rows[0]
            secondary = [
                {
                    "record_id": r["record_id"],
                    "kategori": r["record_type"],
                    "source_sheet": r["source_sheet"],
                    "jam_operasional": r["operational_hour"],
                    "fasilitas": r["fasilitas"],
                    "alamat": r["address"],
                    "kabupaten": r["kabupaten"],
                }
                for r in group_rows[1:]
            ]
            return {
                "status": "ok",
                "record": _serialize_place_row(primary),
                "catatan_sheet_terkait": secondary,
                "provenance": meta,
            }

        candidates: list[dict[str, Any]] = []
        for norm_title in sorted(grouped.keys()):
            best = sorted(grouped[norm_title], key=_row_richness_key)[0]
            candidates.append(
                {
                    "record_id": best["record_id"],
                    "nama": best["title"],
                    "kategori": best["record_type"],
                    "kabupaten": best["kabupaten"],
                    "tarif_ringkas": _format_price_summary(
                        best["harga_min"],
                        best["harga_max"],
                        best["is_gratis"],
                        best["entry_fee_raw"],
                    ),
                    "source_sheet": best["source_sheet"],
                }
            )
            if len(candidates) >= 5:
                break

        return {
            "status": "ambigu",
            "total_kandidat": len(grouped),
            "kandidat": candidates,
            "pesan": (
                "Ditemukan beberapa lokasi yang cocok. "
                "Panggil ulang cek_detail_lokasi dengan nama lengkap atau record_id spesifik."
            ),
            "provenance": meta,
        }
    finally:
        conn.close()


@mcp.tool()
def cari_katalog_wisata(
    kategori: Annotated[
        CategoryLiteral,
        Field(
            description=(
                "Kategori katalog resmi: attraction, accommodation, restaurant, "
                "transport, local_food, atau destination_operations."
            )
        ),
    ],
    kabupaten: Annotated[
        Optional[str],
        Field(
            default=None,
            description=(
                "Filter opsional kabupaten, mis. 'Toba', 'Samosir', 'Simalungun', "
                "'Humbang Hasundutan', atau 'Tapanuli Utara'."
            ),
        ),
    ] = None,
    harga_maks_rupiah: Annotated[
        Optional[int],
        Field(
            default=None,
            ge=0,
            description=(
                "Batas maksimum harga_min dalam Rupiah (>= 0). "
                "Lokasi tanpa nilai harga tercatat tidak disertakan bila filter ini aktif."
            ),
        ),
    ] = None,
    rating_min: Annotated[
        Optional[float],
        Field(default=None, ge=0.0, le=5.0, description="Filter minimum rating (0.0 sampai 5.0)."),
    ] = None,
    hanya_gratis: Annotated[
        bool,
        Field(default=False, description="Jika true, hanya tampilkan lokasi yang eksplisit gratis."),
    ] = False,
    hanya_indikasi_umkm: Annotated[
        bool,
        Field(default=False, description="Jika true, hanya tampilkan lokasi dengan indikasi UMKM."),
    ] = False,
    batas_hasil: Annotated[
        int,
        Field(default=5, ge=1, le=10, description="Jumlah maksimum hasil yang dikembalikan (1-10)."),
    ] = 5,
) -> dict[str, Any]:
    """Cari daftar lokasi wisata, penginapan, restoran, atau transport berdasarkan filter."""
    if harga_maks_rupiah is not None and harga_maks_rupiah < 0:
        raise ToolError("harga_maks_rupiah tidak boleh negatif; masukkan nilai >= 0.")
    if rating_min is not None and (rating_min < 0.0 or rating_min > 5.0):
        raise ToolError("rating_min harus berada di antara 0.0 dan 5.0.")
    if batas_hasil < 1 or batas_hasil > 10:
        raise ToolError("batas_hasil harus di antara 1 dan 10.")

    clauses = ["record_type = ?"]
    params: list[Any] = [kategori]

    kab_clean = kabupaten.strip() if isinstance(kabupaten, str) and kabupaten.strip() else None
    if kab_clean is not None:
        clauses.append("LOWER(kabupaten) = LOWER(?)")
        params.append(kab_clean)

    if harga_maks_rupiah is not None:
        clauses.append("harga_min IS NOT NULL AND harga_min <= ?")
        params.append(harga_maks_rupiah)

    if rating_min is not None:
        clauses.append("rating IS NOT NULL AND rating >= ?")
        params.append(rating_min)

    if hanya_gratis:
        clauses.append("is_gratis = 1")

    if hanya_indikasi_umkm:
        clauses.append("is_umkm = 1")

    where_sql = " AND ".join(clauses)

    conn = _connect_ro()
    try:
        meta = _load_dataset_meta(conn)
        total_matching = conn.execute(
            f"SELECT COUNT(*) FROM places WHERE {where_sql}",
            params,
        ).fetchone()[0]

        rows = conn.execute(
            f"""
            SELECT * FROM places
            WHERE {where_sql}
            ORDER BY
                (rating IS NULL) ASC,
                COALESCE(rating, 0.0) DESC,
                (harga_min IS NULL) ASC,
                COALESCE(harga_min, 0) ASC,
                record_id ASC
            LIMIT ?
            """,
            [*params, batas_hasil],
        ).fetchall()

        items = [_serialize_place_row(r) for r in rows]
        return {
            "status": "ok",
            "filter": {
                "kategori": kategori,
                "kabupaten": kab_clean,
                "harga_maks_rupiah": harga_maks_rupiah,
                "rating_min": rating_min,
                "hanya_gratis": hanya_gratis,
                "hanya_indikasi_umkm": hanya_indikasi_umkm,
                "batas_hasil": batas_hasil,
            },
            "total_matching": int(total_matching),
            "returned_count": len(items),
            "items": items,
            "provenance": meta,
        }
    finally:
        conn.close()


@mcp.tool()
def optimasi_paket_wisata(
    anggaran_rupiah: Annotated[
        int,
        Field(ge=0, description="Batas maksimum anggaran total paket 4 kategori dalam Rupiah (>= 0)."),
    ],
    kabupaten: Annotated[
        Optional[str],
        Field(
            default="Toba",
            description="Kabupaten target, default 'Toba'. Isi null/kosong untuk seluruh kawasan Danau Toba.",
        ),
    ] = "Toba",
    wajib_umkm: Annotated[
        bool,
        Field(default=True, description="Jika true, minimal satu item paket harus berindikasi UMKM."),
    ] = True,
    basis_harga: Annotated[
        Literal["min", "max"],
        Field(default="min", description="Basis biaya solver: 'min' (harga_min) atau 'max' (harga_max)."),
    ] = "min",
    prioritas: Annotated[
        Literal["kualitas", "hemat"],
        Field(
            default="kualitas",
            description=(
                "'kualitas' (bawaan): pilih paket berating terbaik yang masih muat dalam anggaran. "
                "'hemat': pilih paket termurah yang memenuhi syarat."
            ),
        ),
    ] = "kualitas",
) -> dict[str, Any]:
    """Susun paket wisata 4 kategori sesuai anggaran dan UMKM via solver batasan (rating terbaik atau termurah)."""
    if anggaran_rupiah < 0:
        raise ToolError(
            "anggaran_rupiah tidak boleh negatif; masukkan bilangan bulat >= 0 dalam Rupiah, "
            "misalnya 350000."
        )

    kab_clean = kabupaten.strip() if isinstance(kabupaten, str) and kabupaten.strip() else None
    price_col = "harga_min" if basis_harga == "min" else "harga_max"

    category_filters = {
        "homestay": "record_type = 'accommodation'",
        "kuliner": "record_type = 'restaurant'",
        "destinasi_utama": "record_type = 'attraction' AND is_umkm = 0",
        "destinasi_umkm": "record_type = 'attraction' AND is_umkm = 1",
    }

    conn = _connect_ro()
    try:
        meta = _load_dataset_meta(conn)
        domain_data: dict[str, list[ItemWisata]] = {}
        row_by_id: dict[str, sqlite3.Row] = {}
        candidate_counts: dict[str, int] = {}

        kab_sql = " AND LOWER(kabupaten) = LOWER(?)" if kab_clean is not None else ""
        kab_params: list[Any] = [kab_clean] if kab_clean is not None else []

        for var_name, cat_sql in category_filters.items():
            items: list[ItemWisata] = []
            seen_ids: set[str] = set()
            order_clauses = [
                f"{price_col} ASC, (rating IS NULL) ASC, COALESCE(rating, 0.0) DESC, record_id ASC"
            ]
            if prioritas == "kualitas":
                # tambah kandidat berating tertinggi agar solver bisa memanfaatkan anggaran
                order_clauses.append(
                    f"(rating IS NULL) ASC, COALESCE(rating, 0.0) DESC, {price_col} ASC, record_id ASC"
                )
            for umkm_flag, order_sql in ((u, o) for u in (1, 0) for o in order_clauses):
                rows = conn.execute(
                    f"""
                    SELECT * FROM places
                    WHERE {cat_sql}
                      AND {price_col} IS NOT NULL
                      AND is_umkm = ?{kab_sql}
                    ORDER BY {order_sql}
                    LIMIT 15
                    """,
                    [umkm_flag, *kab_params],
                ).fetchall()
                for row in rows:
                    rec_id = row["record_id"]
                    if rec_id in seen_ids:
                        continue
                    seen_ids.add(rec_id)
                    row_by_id[rec_id] = row
                    cost_val = row[price_col]
                    items.append(
                        ItemWisata(
                            id=rec_id,
                            nama=row["title"],
                            kategori=var_name,
                            harga=float(cost_val),
                            lokasi=row["kabupaten"] or "Danau Toba",
                            is_umkm=bool(row["is_umkm"]),
                            skor=float(row["rating"]) if row["rating"] is not None else 0.0,
                        )
                    )
            domain_data[var_name] = items
            candidate_counts[var_name] = len(items)

        empty_categories = [k for k, v in candidate_counts.items() if v == 0]
        if empty_categories:
            return {
                "status": "infeasible",
                "kabupaten": kab_clean or "Seluruh Danau Toba",
                "anggaran_rupiah": anggaran_rupiah,
                "wajib_umkm": wajib_umkm,
                "kandidat_per_kategori": candidate_counts,
                "alasan": (
                    f"Tidak ada kandidat berharga pada kategori {', '.join(empty_categories)} "
                    f"untuk wilayah {kab_clean or 'Danau Toba'}."
                ),
                "provenance": meta,
            }

        solver = TobaCSPSolver(
            domain_data=domain_data,
            budget=float(anggaran_rupiah),
            require_umkm=wajib_umkm,
            objective="max_quality" if prioritas == "kualitas" else "min_cost",
        )
        min_possible = solver._minimum_completion_cost(domain_data, wajib_umkm)
        solusi = solver.solve()

        if solusi is None:
            min_cost_int = int(round(min_possible)) if math.isfinite(min_possible) else None
            return {
                "status": "infeasible",
                "kabupaten": kab_clean or "Seluruh Danau Toba",
                "anggaran_rupiah": anggaran_rupiah,
                "wajib_umkm": wajib_umkm,
                "basis_harga": "estimasi_harga_min" if basis_harga == "min" else "batas_atas_harga_max",
                "biaya_minimum_layak": min_cost_int,
                "kandidat_per_kategori": candidate_counts,
                "nodes_expanded": solver.nodes_expanded,
                "alasan": (
                    f"Anggaran Rp{anggaran_rupiah:,} tidak mencukupi untuk menyusun paket 4 kategori "
                    f"(biaya minimum layak pada basis ini sekitar Rp{min_cost_int:,}).".replace(",", ".")
                    if min_cost_int is not None
                    else "Domain kandidat tidak memenuhi kendala paket wisata."
                ),
                "provenance": meta,
            }

        paket_detail: dict[str, dict[str, Any]] = {}
        total_dipakai = 0
        total_maks: int | None = 0
        jumlah_umkm = 0
        for var_name, item in solusi.items():
            src_row = row_by_id[item.id]
            biaya_item = int(round(item.harga))
            total_dipakai += biaya_item
            if src_row["harga_max"] is None:
                total_maks = None
            elif total_maks is not None:
                total_maks += int(src_row["harga_max"])
            if item.is_umkm:
                jumlah_umkm += 1
            paket_detail[var_name] = {
                "record_id": item.id,
                "nama": item.nama,
                "kabupaten": src_row["kabupaten"],
                "biaya_dipakai": biaya_item,
                "harga_min": src_row["harga_min"],
                "harga_max": src_row["harga_max"],
                "is_gratis": src_row["is_gratis"],
                "is_umkm_indikasi": bool(src_row["is_umkm"]),
                "rating": src_row["rating"],
                "umkm_basis": src_row["umkm_basis"],
                "source_sheet": src_row["source_sheet"],
            }

        return {
            "status": "ok",
            "kabupaten": kab_clean or "Seluruh Danau Toba",
            "anggaran_rupiah": anggaran_rupiah,
            "wajib_umkm": wajib_umkm,
            "basis_harga": "estimasi_harga_min" if basis_harga == "min" else "batas_atas_harga_max",
            "prioritas": prioritas,
            "total_biaya_estimasi": total_dipakai,
            "total_batas_atas_maks": total_maks,
            "sisa_anggaran": anggaran_rupiah - total_dipakai,
            "jumlah_item_indikasi_umkm": jumlah_umkm,
            "nodes_expanded": solver.nodes_expanded,
            "paket": paket_detail,
            "provenance": meta,
        }
    finally:
        conn.close()


@mcp.tool()
def hitung_rute_optimal(
    titik_awal: Annotated[
        str,
        Field(
            description=(
                "Simpul keberangkatan pada graf rute Toba, mis. 'Balige', 'Parapat', 'Muara', "
                "'Bukit_Holbung', 'Bukit_Pahoda'."
            )
        ),
    ],
    daftar_tujuan: Annotated[
        list[str],
        Field(
            min_length=1,
            max_length=5,
            description="Daftar 1 sampai 5 simpul destinasi tujuan pada graf rute Toba.",
        ),
    ],
    batas_jarak_km: Annotated[
        float,
        Field(default=250.0, ge=1.0, description="Batas jarak tempuh maksimum dalam kilometer (>= 1.0)."),
    ] = 250.0,
    algoritma: Annotated[
        Literal["astar", "ucs"],
        Field(
            default="astar",
            description="Algoritma pencarian rute: 'astar' (A* Haversine terskala) atau 'ucs' (Uniform Cost Search).",
        ),
    ] = "astar",
    mode_graf: Annotated[
        Literal["auto", "extended", "m1_baseline"],
        Field(
            default="auto",
            description=(
                "Pilihan graf rute: 'auto' (otomatis memilih baseline M1 bila seluruh simpul ada di 7 simpul awal, "
                "atau graf diperluas 18 simpul untuk destinasi seperti Bukit Holbung/Sibeabea), "
                "'extended' (18 simpul Danau Toba dengan koordinat SQLite & jarak OSRM), atau 'm1_baseline' (7 simpul M1)."
            ),
        ),
    ] = "auto",
) -> dict[str, Any]:
    """Hitung rute terpendek multi-destinasi di kawasan Toba menggunakan A* atau UCS (Milestone 1 & 5)."""
    if not isinstance(algoritma, str) or algoritma not in ("astar", "ucs"):
        raise ToolError("algoritma harus bernilai 'astar' atau 'ucs'.")
    if not isinstance(mode_graf, str) or mode_graf not in (
        "auto",
        "extended",
        "m1_baseline",
    ):
        raise ToolError("mode_graf harus bernilai 'auto', 'extended', atau 'm1_baseline'.")
    try:
        max_distance_km = float(batas_jarak_km)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ToolError("batas_jarak_km harus berupa angka yang finite.") from exc
    if not math.isfinite(max_distance_km):
        raise ToolError("batas_jarak_km harus berupa angka yang finite.")
    if max_distance_km < 1.0:
        raise ToolError("batas_jarak_km minimal bernilai 1.0 kilometer.")
    if not daftar_tujuan or len(daftar_tujuan) > 5:
        raise ToolError("daftar_tujuan wajib memuat 1 sampai 5 simpul destinasi tujuan.")

    selected_mode: Literal["extended", "m1_baseline"]
    if mode_graf == "m1_baseline":
        selected_mode = "m1_baseline"
    elif mode_graf == "extended":
        selected_mode = "extended"
    else:
        m1_graph, m1_meta, _ = get_graph_for_mode("m1_baseline")
        m1_nodes = sorted(m1_graph.coordinates.keys())
        all_raw = [titik_awal, *daftar_tujuan]
        all_in_m1 = all(resolve_node_alias(name, m1_nodes, m1_meta) is not None for name in all_raw)
        selected_mode = "m1_baseline" if all_in_m1 else "extended"

    graph, node_meta, edge_meta = get_graph_for_mode(selected_mode)
    valid_nodes = sorted(graph.coordinates.keys())

    start_node = _resolve_graph_node(titik_awal, valid_nodes, node_meta)
    targets: list[str] = []
    for raw_target in daftar_tujuan:
        resolved_target = _resolve_graph_node(raw_target, valid_nodes, node_meta)
        if resolved_target not in targets:
            targets.append(resolved_target)

    search_fn = a_star_search if algoritma == "astar" else uniform_cost_search
    t0 = time.perf_counter()
    result = search_fn(graph, start_node, targets, max_distance_km)
    compute_ms = round((time.perf_counter() - t0) * 1000.0, 4)
    comparison = compare_route_algorithms(graph, start_node, targets, max_distance_km)

    source_note = (
        "Perhitungan rute menggunakan algoritma A*/UCS internal (Milestone 1) pada graf diperluas "
        "18 simpul Danau Toba. OSRM menggunakan data jalan lokal yang disimpan saat graf dibangun. "
        "Jarak feri adalah estimasi geometris. Lintasan feri dan jadwal tidak diverifikasi."
        if selected_mode == "extended"
        else "Simulasi graf contoh M1 pada search.py. Jarak dan lokasi tidak untuk navigasi."
    )

    if result is None:
        return {
            "status": "infeasible",
            "mode_graf_dipakai": selected_mode,
            "algoritma": algoritma,
            "titik_awal": start_node,
            "daftar_tujuan": targets,
            "batas_jarak_km": max_distance_km,
            "waktu_komputasi_ms": compute_ms,
            "perbandingan_algoritma": comparison,
            "pesan": (
                f"Tidak ditemukan rute mengunjungi {', '.join(targets)} dari {start_node} "
                f"dalam batas jarak {max_distance_km:.1f} km pada graf {selected_mode}."
            ),
            "catatan_sumber": source_note,
        }

    total_km = round(result.g_cost, 2)
    path_coords = []
    for nid in result.path:
        meta = node_meta.get(nid)
        lat, lon = graph.coordinates[nid]
        path_coords.append(
            {
                "node": nid,
                "display_name": meta.display_name if meta else nid.replace("_", " "),
                "kabupaten": meta.kabupaten if meta else "Danau Toba",
                "lat": float(lat),
                "lon": float(lon),
                "sqlite_record_id": meta.sqlite_record_id if meta else None,
            }
        )

    segments, distance_summary = build_segments_and_provenance(result.path, edge_meta)

    return {
        "status": "ok",
        "mode_graf_dipakai": selected_mode,
        "algoritma": algoritma,
        "titik_awal": start_node,
        "daftar_tujuan": targets,
        "lintasan": list(result.path),
        "lintasan_teks": reconstruct_path_str(result.path),
        "lintasan_koordinat": path_coords,
        "segmen": segments,
        "ringkasan_sumber_jarak": distance_summary,
        "total_jarak_km": total_km,
        "batas_jarak_km": max_distance_km,
        "sisa_batas_km": round(max_distance_km - total_km, 2),
        "node_terekspansi": result.expanded,
        "waktu_komputasi_ms": compute_ms,
        "skala_heuristik_rho": round(graph.min_edge_to_haversine_ratio(), 4),
        "perbandingan_algoritma": comparison,
        "catatan_sumber": source_note,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio", show_banner=False)
