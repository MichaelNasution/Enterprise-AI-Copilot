"""Visualisasi statistik basis data operasional dan benchmark A* vs UCS (Milestone 5)."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure

from src.build_operational_db import DEFAULT_DB_PATH
from src.route_graph import compare_route_algorithms, get_graph_for_mode


_TEAL = "#2F5E5B"
_TERRACOTTA = "#9E473D"
_SLATE = "#858279"
_BG = "#FFFFFF"
_TEXT = "#232422"
_MUTED = "#5E5D58"
_BORDER = "#E2DFD5"


def load_operational_stats(db_path: Path | None = None) -> dict[str, Any]:
    """Muat statistik aktual 404 record dari data/toba_operational.db (mode read-only)."""
    env_db = os.environ.get("TOBA_OPERATIONAL_DB", "").strip()
    resolved = (db_path or (Path(env_db) if env_db else DEFAULT_DB_PATH)).resolve()
    if not resolved.is_file():
        return {
            "available": False,
            "total_records": 0,
            "total_umkm": 0,
            "total_gratis": 0,
            "with_coords": 0,
            "by_kabupaten": [],
            "by_type": [],
        }

    conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True, timeout=3.0)
    conn.row_factory = sqlite3.Row
    try:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_records,
                COALESCE(SUM(is_umkm), 0) AS total_umkm,
                COALESCE(SUM(is_gratis), 0) AS total_gratis,
                COALESCE(SUM(CASE WHEN lat IS NOT NULL AND lon IS NOT NULL THEN 1 ELSE 0 END), 0) AS with_coords
            FROM places
            """
        ).fetchone()

        by_kab_rows = conn.execute(
            """
            SELECT
                COALESCE(kabupaten, 'Belum Terpetakan') AS kabupaten,
                COUNT(*) AS total,
                COALESCE(SUM(is_umkm), 0) AS umkm
            FROM places
            GROUP BY COALESCE(kabupaten, 'Belum Terpetakan')
            ORDER BY total DESC, kabupaten ASC
            """
        ).fetchall()

        by_type_rows = conn.execute(
            """
            SELECT
                record_type,
                COUNT(*) AS total,
                COALESCE(SUM(is_umkm), 0) AS umkm,
                COALESCE(SUM(is_gratis), 0) AS gratis
            FROM places
            GROUP BY record_type
            ORDER BY total DESC, record_type ASC
            """
        ).fetchall()

        return {
            "available": True,
            "total_records": int(totals["total_records"]),
            "total_umkm": int(totals["total_umkm"]),
            "total_gratis": int(totals["total_gratis"]),
            "with_coords": int(totals["with_coords"]),
            "by_kabupaten": [
                {
                    "kabupaten": str(r["kabupaten"]),
                    "total": int(r["total"]),
                    "umkm": int(r["umkm"]),
                }
                for r in by_kab_rows
            ],
            "by_type": [
                {
                    "record_type": str(r["record_type"]),
                    "total": int(r["total"]),
                    "umkm": int(r["umkm"]),
                    "gratis": int(r["gratis"]),
                }
                for r in by_type_rows
            ],
        }
    finally:
        conn.close()


def build_tourism_distribution_figure(stats: dict[str, Any]) -> Figure:
    """Bangun grafik sebaran 404 record wisata & indikasi UMKM per kabupaten (SQLite nyata)."""
    fig = Figure(figsize=(6.4, 3.6), dpi=120, facecolor=_BG)
    ax = fig.add_subplot(111)
    ax.set_facecolor(_BG)

    rows = list(stats.get("by_kabupaten") or [])
    if not rows:
        ax.text(0.5, 0.5, "Basis data operasional belum tersedia", ha="center", va="center", color=_SLATE)
        ax.set_axis_off()
        fig.tight_layout()
        return fig

    rows_rev = list(reversed(rows))
    labels = [r["kabupaten"] for r in rows_rev]
    umkm_vals = [r["umkm"] for r in rows_rev]
    non_umkm_vals = [max(0, r["total"] - r["umkm"]) for r in rows_rev]
    y_pos = list(range(len(labels)))

    ax.barh(y_pos, umkm_vals, color=_TERRACOTTA, label="Indikasi UMKM")
    ax.barh(y_pos, non_umkm_vals, left=umkm_vals, color=_TEAL, label="Non-UMKM / Umum")

    max_val = max((r["total"] for r in rows_rev), default=10)
    for y, r in zip(y_pos, rows_rev):
        ax.text(
            r["total"] + max(1.5, max_val * 0.015),
            y,
            f"{r['total']} ({r['umkm']} UMKM)",
            va="center",
            ha="left",
            fontsize=8.5,
            color=_TEXT,
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9, color=_TEXT)
    ax.set_xlim(0, max_val * 1.32)
    ax.set_xlabel("Jumlah Record (Snapshot SQLite)", fontsize=9, color=_MUTED)
    ax.set_title(
        f"Sebaran {stats.get('total_records', 0)} Record Wisata & Indikasi UMKM per Kabupaten",
        fontsize=10.5,
        fontweight="bold",
        color=_TEXT,
        pad=10,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(_BORDER)
    ax.spines["bottom"].set_color(_BORDER)
    ax.grid(axis="x", linestyle="--", alpha=0.35, color=_SLATE)
    ax.legend(loc="lower right", frameon=True, facecolor=_BG, edgecolor=_BORDER, fontsize=8.5)
    fig.tight_layout()
    return fig


def build_algorithm_comparison_figure(
    comparison: dict[str, Any] | None = None,
    *,
    graph_mode: str = "extended",
    route_label: str | None = None,
) -> Figure:
    """Bangun grafik perbandingan efisiensi node & waktu komputasi A* vs UCS (M1)."""
    active_comp = comparison
    active_label = route_label

    if active_comp is None:
        selected = "m1_baseline" if graph_mode == "m1_baseline" else "extended"
        graph, _, _ = get_graph_for_mode(selected)
        if selected == "m1_baseline":
            active_comp = compare_route_algorithms(graph, "Balige", ["Muara", "Parapat"], 250.0)
            active_label = active_label or "Baseline M1: Balige -> Muara -> Parapat"
        else:
            active_comp = compare_route_algorithms(graph, "Parapat", ["Bukit_Holbung"], 500.0)
            active_label = active_label or "Baseline Graf 18 Simpul: Parapat -> Bukit Holbung"

    fig = Figure(figsize=(6.4, 3.0), dpi=120, facecolor=_BG)
    ax1 = fig.add_subplot(121)
    ax2 = fig.add_subplot(122)

    astar = active_comp.get("astar") or {}
    ucs = active_comp.get("ucs") or {}

    if not (astar.get("feasible") and ucs.get("feasible")):
        ax1.text(0.5, 0.5, "Rute tidak layak dalam batas jarak", ha="center", va="center", color=_SLATE)
        ax1.set_axis_off()
        ax2.set_axis_off()
        fig.tight_layout()
        return fig

    algos = ["A* (Admissible)", "UCS"]
    colors = [_TEAL, _SLATE]

    nodes = [int(astar.get("node_terekspansi") or 0), int(ucs.get("node_terekspansi") or 0)]
    times = [float(astar.get("waktu_ms") or 0.0), float(ucs.get("waktu_ms") or 0.0)]

    for ax, vals, ylabel, title in (
        (ax1, nodes, "Jumlah Node Diekspansi", "Ekspansi Ruang Keadaan (Lebih Kecil Lebih Efisien)"),
        (ax2, times, "Waktu Komputasi (ms)", "Kecepatan Eksekusi Lokal"),
    ):
        ax.set_facecolor(_BG)
        bars = ax.bar(algos, vals, color=colors, width=0.5)
        ymax = max(vals) if max(vals) > 0 else 1.0
        ax.set_ylim(0, ymax * 1.28)
        for bar, val in zip(bars, vals):
            fmt = f"{val}" if isinstance(val, int) else f"{val:.3f} ms"
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + ymax * 0.04,
                fmt,
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold",
                color=_TEXT,
            )
        ax.set_ylabel(ylabel, fontsize=8.5, color=_MUTED)
        ax.set_title(title, fontsize=9, fontweight="bold", color=_TEXT, pad=8)
        ax.tick_params(axis="x", labelsize=8.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(_BORDER)
        ax.spines["bottom"].set_color(_BORDER)
        ax.grid(axis="y", linestyle="--", alpha=0.35, color=_SLATE)

    red_pct = active_comp.get("node_reduction_pct", 0.0)
    dist_km = astar.get("total_jarak_km", "-")
    fig.suptitle(
        f"{active_label or 'Perbandingan Rute'}: Optimal {dist_km} km (Hemat Node A*: {red_pct}%)",
        fontsize=9.8,
        fontweight="bold",
        color=_TEXT,
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.91])
    return fig
