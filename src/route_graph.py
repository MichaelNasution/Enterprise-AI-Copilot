"""Loader graf rute diperluas (18 simpul), resolusi alias, dan pembanding A* vs UCS (Milestone 5)."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import polyline

from search import TobaGraph, a_star_search, build_toba_graph, uniform_cost_search
from src.build_operational_db import normalize_text
from src.build_route_graph import DEFAULT_ROUTE_GRAPH_PATH, _haversine_km, valid_road_geometry


GraphMode = Literal["extended", "m1_baseline"]

_M1_KABUPATEN: dict[str, str] = {
    "Balige": "Toba",
    "Muara": "Tapanuli Utara",
    "Parapat": "Simalungun",
    "Tomok": "Samosir",
    "Bukit_Pahoda": "Samosir (koordinat contoh M1)",
    "Desa_Ulos_Meat": "Toba",
    "Ambarita": "Samosir",
}


@dataclass(frozen=True)
class RouteNodeMeta:
    """Metadata geospasial dan asal koordinat untuk satu simpul graf rute."""

    node_id: str
    display_name: str
    kabupaten: str
    region_group: str
    lat: float
    lon: float
    sqlite_record_id: str | None
    coordinate_source: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class RouteEdgeMeta:
    """Metadata ruas penghubung dan status verifikasi jarak (OSRM vs estimasi)."""

    src: str
    dst: str
    distance_km: float
    haversine_km: float
    mode: str
    distance_verification: str
    road_points: tuple[tuple[float, float], ...] = ()


@lru_cache(maxsize=4)
def _load_extended_cached(
    resolved_path_str: str,
) -> tuple[TobaGraph, dict[str, RouteNodeMeta], dict[tuple[str, str], RouteEdgeMeta]]:
    """Muat graf diperluas dari JSON statis sekali saja dan bangun struktur TobaGraph."""
    payload = json.loads(Path(resolved_path_str).read_text(encoding="utf-8"))
    graph = TobaGraph()
    node_meta: dict[str, RouteNodeMeta] = {}
    edge_meta: dict[tuple[str, str], RouteEdgeMeta] = {}

    for item in payload.get("nodes", []):
        nid = str(item["node_id"])
        lat = float(item["lat"])
        lon = float(item["lon"])
        graph.add_node(nid, lat, lon)
        node_meta[nid] = RouteNodeMeta(
            node_id=nid,
            display_name=str(item.get("display_name") or nid.replace("_", " ")),
            kabupaten=str(item.get("kabupaten") or "Danau Toba"),
            region_group=str(item.get("region_group") or "Danau Toba"),
            lat=lat,
            lon=lon,
            sqlite_record_id=item.get("sqlite_record_id"),
            coordinate_source=str(item.get("coordinate_source") or "sqlite_operational_db"),
            aliases=tuple(str(a) for a in (item.get("aliases") or [nid, nid.replace("_", " ")])),
        )

    directed = payload.get("directed", False)
    for edge in payload.get("edges", []):
        src = str(edge["from"])
        dst = str(edge["to"])
        dist_km = float(edge["distance_km"])
        hav_km = float(edge.get("haversine_km") or dist_km)
        mode = str(edge.get("mode") or "road")
        verif = str(edge.get("distance_verification") or "estimated_haversine_scaled")
        points = []
        encoded = edge.get("polyline6")
        if mode == "road" and verif == "osrm_verified_road" and isinstance(encoded, str):
            try:
                decoded = polyline.decode(encoded, precision=6)
                if valid_road_geometry(decoded, graph.coordinates[src], graph.coordinates[dst], dist_km):
                    points = decoded
            except (IndexError, ValueError, TypeError, OverflowError):
                pass  # Data geometri rusak. Tetap tampilkan pin dan jarak.
        graph.add_edge(src, dst, dist_km, bidirectional=not directed)
        edge_meta[(src, dst)] = RouteEdgeMeta(
            src=src,
            dst=dst,
            distance_km=dist_km,
            haversine_km=hav_km,
            mode=mode,
            distance_verification=verif,
            road_points=tuple(points),
        )
        if not directed:  # Graf v1 hanya menyimpan jarak dua arah.
            edge_meta[(dst, src)] = RouteEdgeMeta(dst, src, dist_km, hav_km, mode, verif)

    return graph, node_meta, edge_meta


def load_extended_toba_graph(
    graph_path: Path | None = None,
) -> tuple[TobaGraph, dict[str, RouteNodeMeta], dict[tuple[str, str], RouteEdgeMeta]]:
    """Ambil graf diperluas 18 simpul Danau Toba dari artefak JSON lokal."""
    target = (graph_path or DEFAULT_ROUTE_GRAPH_PATH).resolve()
    if not target.is_file():
        raise FileNotFoundError(
            f"Artefak graf rute diperluas tidak ditemukan di '{target}'. "
            "Jalankan 'uv run --locked python -m src.build_route_graph'."
        )
    return _load_extended_cached(str(target))


def get_m1_baseline_graph() -> (
    tuple[TobaGraph, dict[str, RouteNodeMeta], dict[tuple[str, str], RouteEdgeMeta]]
):
    """Bungkus build_toba_graph() M1 (7 simpul) tanpa mengubah search.py."""
    graph = build_toba_graph()
    node_meta: dict[str, RouteNodeMeta] = {}
    for nid, (lat, lon) in graph.coordinates.items():
        node_meta[nid] = RouteNodeMeta(
            node_id=nid,
            display_name=nid.replace("_", " "),
            kabupaten=_M1_KABUPATEN.get(nid, "Danau Toba"),
            region_group="Baseline M1",
            lat=float(lat),
            lon=float(lon),
            sqlite_record_id=None,
            coordinate_source="m1_search_py_baseline",
            aliases=(nid, nid.replace("_", " ")),
        )

    edge_meta: dict[tuple[str, str], RouteEdgeMeta] = {}
    for src, neighbors in graph.adjacency.items():
        lat1, lon1 = graph.coordinates[src]
        for dst, dist_km in neighbors:
            lat2, lon2 = graph.coordinates[dst]
            is_ferry = {src, dst} == {"Parapat", "Tomok"}
            edge_meta[(src, dst)] = RouteEdgeMeta(
                src=src,
                dst=dst,
                distance_km=float(dist_km),
                haversine_km=round(_haversine_km(lat1, lon1, lat2, lon2), 2),
                mode="ferry" if is_ferry else "road",
                distance_verification="m1_baseline_static",
            )
    return graph, node_meta, edge_meta


def get_graph_for_mode(
    mode_graf: GraphMode = "extended",
    *,
    graph_path: Path | None = None,
) -> tuple[TobaGraph, dict[str, RouteNodeMeta], dict[tuple[str, str], RouteEdgeMeta]]:
    """Pilih graf rute sesuai mode ('extended' 18 simpul atau 'm1_baseline' 7 simpul)."""
    if mode_graf == "m1_baseline":
        return get_m1_baseline_graph()
    return load_extended_toba_graph(graph_path=graph_path)


def resolve_node_alias(
    raw_name: str,
    valid_nodes: list[str],
    node_meta: Mapping[str, RouteNodeMeta] | None = None,
) -> str | None:
    """Cocokkan nama masukan (termasuk alias manusiawi) ke node_id resmi secara deterministik."""
    norm_input = normalize_text(raw_name or "")
    if not norm_input:
        return None

    # 1. Pencocokan persis terhadap node_id
    for node in valid_nodes:
        if normalize_text(node) == norm_input:
            return node

    # 2. Pencocokan persis terhadap daftar alias simpul
    if node_meta:
        for node in valid_nodes:
            meta = node_meta.get(node)
            if not meta:
                continue
            for alias in meta.aliases:
                if normalize_text(alias) == norm_input:
                    return node

        # 3. Pencocokan unik seluruh token pada nama/alias (mis. "Bukit Holbung" -> Bukit_Holbung)
        tokens = [tok for tok in norm_input.split() if len(tok) >= 2]
        if tokens:
            candidates: list[str] = []
            for node in valid_nodes:
                meta = node_meta.get(node)
                searchable = " ".join(
                    [normalize_text(node), *(normalize_text(a) for a in (meta.aliases if meta else ()))]
                )
                if all(tok in searchable for tok in tokens):
                    candidates.append(node)
            if len(candidates) == 1:
                return candidates[0]

    return None


def compare_route_algorithms(
    graph: TobaGraph,
    start: str,
    targets: list[str],
    budget: float,
) -> dict[str, Any]:
    """Jalankan A* dan UCS pada kueri yang sama untuk mengukur efisiensi ekspansi node & waktu."""
    t0_astar = time.perf_counter()
    res_astar = a_star_search(graph, start, targets, float(budget))
    ms_astar = round((time.perf_counter() - t0_astar) * 1000.0, 4)

    t0_ucs = time.perf_counter()
    res_ucs = uniform_cost_search(graph, start, targets, float(budget))
    ms_ucs = round((time.perf_counter() - t0_ucs) * 1000.0, 4)

    astar_info = (
        {
            "feasible": True,
            "total_jarak_km": round(res_astar.g_cost, 2),
            "node_terekspansi": int(res_astar.expanded),
            "waktu_ms": ms_astar,
            "lintasan": list(res_astar.path),
        }
        if res_astar is not None
        else {"feasible": False, "total_jarak_km": None, "node_terekspansi": None, "waktu_ms": ms_astar, "lintasan": []}
    )
    ucs_info = (
        {
            "feasible": True,
            "total_jarak_km": round(res_ucs.g_cost, 2),
            "node_terekspansi": int(res_ucs.expanded),
            "waktu_ms": ms_ucs,
            "lintasan": list(res_ucs.path),
        }
        if res_ucs is not None
        else {"feasible": False, "total_jarak_km": None, "node_terekspansi": None, "waktu_ms": ms_ucs, "lintasan": []}
    )

    optimal_match = (
        (res_astar is None and res_ucs is None)
        or (
            res_astar is not None
            and res_ucs is not None
            and math.isclose(res_astar.g_cost, res_ucs.g_cost, rel_tol=1e-6)
        )
    )
    reduction_count = 0
    reduction_pct = 0.0
    if res_astar is not None and res_ucs is not None and res_ucs.expanded > 0:
        reduction_count = int(res_ucs.expanded - res_astar.expanded)
        reduction_pct = round((reduction_count / res_ucs.expanded) * 100.0, 1)

    return {
        "astar": astar_info,
        "ucs": ucs_info,
        "optimal_cost_match": optimal_match,
        "node_reduction_count": reduction_count,
        "node_reduction_pct": reduction_pct,
        "skala_heuristik_rho": round(graph.min_edge_to_haversine_ratio(), 4),
    }


def build_segments_and_provenance(
    path: tuple[str, ...],
    edge_meta: Mapping[tuple[str, str], RouteEdgeMeta],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Ekstrak daftar segmen lintasan dan ringkasan asal jarak (terverifikasi OSRM vs estimasi)."""
    segments: list[dict[str, Any]] = []
    verified_road_km = 0.0
    estimated_ferry_km = 0.0
    estimated_other_km = 0.0
    verified_count = 0
    estimated_count = 0

    for idx in range(len(path) - 1):
        src = path[idx]
        dst = path[idx + 1]
        meta = edge_meta.get((src, dst))
        if meta is None:
            continue
        dist_km = round(float(meta.distance_km), 2)
        verif = meta.distance_verification
        if verif == "osrm_verified_road":
            verified_road_km += dist_km
            verified_count += 1
        elif verif == "estimated_ferry_crossing":
            estimated_ferry_km += dist_km
            estimated_count += 1
        else:
            estimated_other_km += dist_km
            estimated_count += 1

        segments.append(
            {
                "from": src,
                "to": dst,
                "distance_km": dist_km,
                "mode": meta.mode,
                "distance_verification": verif,
                "geometri_jalan_tersedia": bool(meta.road_points),
            }
        )

    provenance = {
        "total_segmen": len(segments),
        "segmen_terverifikasi_osrm": verified_count,
        "segmen_estimasi": estimated_count,
        "jarak_terverifikasi_osrm_km": round(verified_road_km, 2),
        "jarak_estimasi_feri_km": round(estimated_ferry_km, 2),
        "jarak_estimasi_lain_km": round(estimated_other_km, 2),
        "status_label": (
            "Campuran Jalan Terverifikasi OSRM & Estimasi Feri/Graf"
            if verified_count > 0 and estimated_count > 0
            else (
                "Jarak Jalan Terverifikasi OSRM (Dibekukan Lokal)"
                if verified_count > 0
                else "Estimasi Jarak Graf Contoh / Feri"
            )
        ),
    }
    return segments, provenance
