"""Pembangun graf rute diperluas (18 simpul Danau Toba) ke data/toba_route_graph.json (Milestone 5)."""

from __future__ import annotations

import heapq
import json
import math
import os
import sqlite3
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polyline

from search import TobaGraph, a_star_search, heuristic, uniform_cost_search
from src.build_operational_db import DEFAULT_DB_PATH


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ROUTE_GRAPH_PATH = ROOT_DIR / "data" / "toba_route_graph.json"
OSRM_BASE_URL = "https://router.project-osrm.org/route/v1/driving"


@dataclass(frozen=True)
class NodeBlueprint:
    """Spesifikasi satu simpul wisata atau titik transit kawasan Danau Toba."""

    node_id: str
    display_name: str
    kabupaten: str
    sqlite_record_id: str | None
    fallback_lat: float
    fallback_lon: float
    aliases: tuple[str, ...] = ()
    region_group: str = "Toba"


NODE_BLUEPRINTS: tuple[NodeBlueprint, ...] = (
    NodeBlueprint(
        node_id="Balige",
        display_name="Balige (Pusat Kota)",
        kabupaten="Toba",
        sqlite_record_id=None,
        fallback_lat=2.3336,
        fallback_lon=99.0678,
        aliases=("Balige", "Kota Balige", "Pusat Kota Balige"),
        region_group="Toba Selatan",
    ),
    NodeBlueprint(
        node_id="Pantai_Lumban_Bulbul",
        display_name="Pantai Pasir Putih Lumban Bul-bul Balige",
        kabupaten="Toba",
        sqlite_record_id="9730123eaff5fd42d751",
        fallback_lat=2.3492596002020694,
        fallback_lon=99.07327785959252,
        aliases=(
            "Pantai Lumban Bul-bul",
            "Pantai Lumban Bulbul",
            "Lumban Bul-bul",
            "Lumban Bulbul",
            "Pantai Pasir Putih Lumban Bul-bul",
        ),
        region_group="Toba Selatan",
    ),
    NodeBlueprint(
        node_id="Bukit_Pahoda",
        display_name="Bukit Pahoda (Balige)",
        kabupaten="Toba",
        sqlite_record_id="76bad4392165d9c922c3",
        fallback_lat=2.34938999309088,
        fallback_lon=99.04028385235127,
        aliases=("Bukit Pahoda", "Pahoda", "Bukit Pahoda Balige"),
        region_group="Toba Selatan",
    ),
    NodeBlueprint(
        node_id="Desa_Ulos_Meat",
        display_name="Desa Wisata / Penatapan Meat Balige",
        kabupaten="Toba",
        sqlite_record_id="5410b836e58a6324f638",
        fallback_lat=2.3375240759130342,
        fallback_lon=99.00538132536288,
        aliases=("Desa Ulos Meat", "Penatapan Meat", "Penatapan Meat Balige", "Meat"),
        region_group="Toba Selatan",
    ),
    NodeBlueprint(
        node_id="Muara",
        display_name="Muara (Tapanuli Utara)",
        kabupaten="Tapanuli Utara",
        sqlite_record_id=None,
        fallback_lat=2.2167,
        fallback_lon=98.9833,
        aliases=("Muara", "Pelabuhan Muara"),
        region_group="Toba Selatan",
    ),
    NodeBlueprint(
        node_id="Geosite_Sipinsur",
        display_name="Geosite Sipinsur",
        kabupaten="Humbang Hasundutan",
        sqlite_record_id="b552a0fb7f79dbcfcbd5",
        fallback_lat=2.3293591970762058,
        fallback_lon=98.88132952351594,
        aliases=("Sipinsur", "Geosite Sipinsur", "Taman Wisata Sipinsur"),
        region_group="Toba Barat Daya",
    ),
    NodeBlueprint(
        node_id="Parapat",
        display_name="Parapat (Gerbang Danau Toba)",
        kabupaten="Simalungun",
        sqlite_record_id="5990d044cc969c0535c8",
        fallback_lat=2.6635967972984407,
        fallback_lon=98.94246743704545,
        aliases=("Parapat", "Kota Parapat"),
        region_group="Gerbang Timur",
    ),
    NodeBlueprint(
        node_id="Ajibata",
        display_name="Pelabuhan Ajibata",
        kabupaten="Toba",
        sqlite_record_id="092ff034b103565f06c5",
        fallback_lat=2.659278260261069,
        fallback_lon=98.93480379201915,
        aliases=("Ajibata", "Pelabuhan Ajibata"),
        region_group="Gerbang Timur",
    ),
    NodeBlueprint(
        node_id="Tomok",
        display_name="Desa Wisata Tomok",
        kabupaten="Samosir",
        sqlite_record_id="2beec4031d0102e75bf2",
        fallback_lat=2.6520233615901345,
        fallback_lon=98.86097999499678,
        aliases=("Tomok", "Desa Wisata Tomok", "Desa Wisata Tomok Parsaoran", "Pelabuhan Tomok"),
        region_group="Samosir Timur",
    ),
    NodeBlueprint(
        node_id="Tuktuk_Siadong",
        display_name="Tuktuk Siadong",
        kabupaten="Samosir",
        sqlite_record_id="71d3b399759a984cfaff",
        fallback_lat=2.670125327026093,
        fallback_lon=98.8607394073619,
        aliases=("Tuktuk", "Tuktuk Siadong", "TukTuk Siadong"),
        region_group="Samosir Timur",
    ),
    NodeBlueprint(
        node_id="Ambarita",
        display_name="Ambarita (Samosir)",
        kabupaten="Samosir",
        sqlite_record_id=None,
        fallback_lat=2.6667,
        fallback_lon=98.8333,
        aliases=("Ambarita", "Pelabuhan Ambarita", "Batu Kursi Raja Siallagan"),
        region_group="Samosir Timur",
    ),
    NodeBlueprint(
        node_id="Simanindo",
        display_name="Simanindo (Museum Huta Bolon)",
        kabupaten="Samosir",
        sqlite_record_id="9911cf87c38b472023e6",
        fallback_lat=2.752495075783331,
        fallback_lon=98.74411332568928,
        aliases=("Simanindo", "Museum Huta Bolon Simanindo"),
        region_group="Samosir Utara",
    ),
    NodeBlueprint(
        node_id="Kampung_Ulos_Hutaraja",
        display_name="Kampung Ulos Hutaraja",
        kabupaten="Samosir",
        sqlite_record_id="8c929ccd0bbf41a995c4",
        fallback_lat=2.66421841107743,
        fallback_lon=98.68906971219853,
        aliases=("Kampung Ulos Hutaraja", "Hutaraja", "Kampung Ulos"),
        region_group="Samosir Barat",
    ),
    NodeBlueprint(
        node_id="Pangururan",
        display_name="Pangururan (Waterfront City / Aek Rangat)",
        kabupaten="Samosir",
        sqlite_record_id="2c1fd90eafc66b8eecae",
        fallback_lat=2.618962358400672,
        fallback_lon=98.67544479814435,
        aliases=("Pangururan", "Aek Rangat Pangururan", "Waterfront City Pangururan"),
        region_group="Samosir Barat",
    ),
    NodeBlueprint(
        node_id="Bukit_Sibeabea",
        display_name="Bukit Sibeabea",
        kabupaten="Samosir",
        sqlite_record_id="cf1eddca1bb135490292",
        fallback_lat=2.5509849707538286,
        fallback_lon=98.67231159499654,
        aliases=("Bukit Sibeabea", "Sibeabea", "Patung Yesus Bukit Sibeabea"),
        region_group="Samosir Barat",
    ),
    NodeBlueprint(
        node_id="Bukit_Holbung",
        display_name="Bukit Holbung",
        kabupaten="Samosir",
        sqlite_record_id="a2ab6cd8f9238d54ee93",
        fallback_lat=2.5305337914347272,
        fallback_lon=98.69783122383308,
        aliases=("Bukit Holbung", "Holbung", "Bukit Teletubbies Holbung"),
        region_group="Samosir Selatan",
    ),
    NodeBlueprint(
        node_id="Air_Terjun_Efrata",
        display_name="Air Terjun Efrata",
        kabupaten="Samosir",
        sqlite_record_id="67cffd16fcbb8029fb28",
        fallback_lat=2.537091727190248,
        fallback_lon=98.64495212082959,
        aliases=("Air Terjun Efrata", "Efrata"),
        region_group="Samosir Barat",
    ),
    NodeBlueprint(
        node_id="Air_Terjun_Sipisopiso",
        display_name="Air Terjun Sipisopiso (Tongging)",
        kabupaten="Karo",
        sqlite_record_id="f804ab64e7d0b033f2e0",
        fallback_lat=2.9167551705008496,
        fallback_lon=98.51951452083213,
        aliases=("Air Terjun Sipisopiso", "Air Terjun Sipiso-piso", "Sipisopiso", "Sipiso-piso", "Tongging"),
        region_group="Karo Utara",
    ),
)

# Koridor geografis realistis (jalan darat + penyeberangan feri danau).
EDGE_CORRIDORS: tuple[tuple[str, str, str], ...] = (
    # Koridor Selatan (Toba - Taput - Humbahas)
    ("Balige", "Pantai_Lumban_Bulbul", "road"),
    ("Balige", "Bukit_Pahoda", "road"),
    ("Pantai_Lumban_Bulbul", "Bukit_Pahoda", "road"),
    ("Bukit_Pahoda", "Desa_Ulos_Meat", "road"),
    ("Desa_Ulos_Meat", "Muara", "road"),
    ("Muara", "Geosite_Sipinsur", "road"),
    ("Balige", "Parapat", "road"),
    ("Desa_Ulos_Meat", "Parapat", "road"),
    # Gerbang Timur & Penyeberangan Feri Danau Toba
    ("Parapat", "Ajibata", "road"),
    ("Ajibata", "Tomok", "ferry"),
    ("Parapat", "Tomok", "ferry"),
    # Lingkar Pulau Samosir
    ("Tomok", "Tuktuk_Siadong", "road"),
    ("Tuktuk_Siadong", "Ambarita", "road"),
    ("Tomok", "Ambarita", "road"),
    ("Ambarita", "Simanindo", "road"),
    ("Simanindo", "Kampung_Ulos_Hutaraja", "road"),
    ("Kampung_Ulos_Hutaraja", "Pangururan", "road"),
    ("Tomok", "Pangururan", "road"),
    ("Pangururan", "Bukit_Sibeabea", "road"),
    ("Bukit_Sibeabea", "Bukit_Holbung", "road"),
    ("Bukit_Sibeabea", "Air_Terjun_Efrata", "road"),
    ("Bukit_Holbung", "Air_Terjun_Efrata", "road"),
    # Koridor Jembatan Tano Ponggol / Tele menuju Sipinsur & Sipisopiso
    ("Air_Terjun_Efrata", "Geosite_Sipinsur", "road"),
    ("Pangururan", "Air_Terjun_Sipisopiso", "road"),
    ("Parapat", "Air_Terjun_Sipisopiso", "road"),
)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Hitung jarak great-circle (km) di permukaan bumi."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(h))


def _load_sqlite_coordinates(db_path: Path) -> dict[str, dict[str, Any]]:
    """Ambil koordinat nyata dari data/toba_operational.db dalam mode read-only."""
    resolved = db_path.resolve()
    if not resolved.exists():
        return {}
    conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT record_id, title, kabupaten, lat, lon FROM places WHERE lat IS NOT NULL AND lon IS NOT NULL"
        ).fetchall()
        return {
            str(r["record_id"]): {
                "title": r["title"],
                "kabupaten": r["kabupaten"],
                "lat": float(r["lat"]),
                "lon": float(r["lon"]),
            }
            for r in rows
        }
    finally:
        conn.close()


def valid_road_geometry(
    points: list[tuple[float, float]],
    start: tuple[float, float],
    end: tuple[float, float],
    distance_km: float,
) -> bool:
    """Tolak garis pintas, koordinat tertukar, dan lintasan yang tidak cocok dengan ruas."""
    if len(points) < 3 or not math.isfinite(distance_km) or distance_km <= 0:
        return False
    if any(not (-90 <= lat <= 90 and -180 <= lon <= 180) for lat, lon in points):
        return False
    # Pin objek wisata bisa berjarak beberapa ratus meter dari akses kendaraan.
    if _haversine_km(*start, *points[0]) > 0.5 or _haversine_km(*end, *points[-1]) > 0.5:
        return False
    length = 0.0
    for p, q in zip(points, points[1:]):
        gap = _haversine_km(*p, *q)
        if gap > 1.0:
            return False
        length += gap
    return math.isclose(length, distance_km, rel_tol=0.02, abs_tol=0.01)


def _query_osrm_road(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    *,
    timeout_sec: float = 30.0,
) -> tuple[float, str] | None:
    """Ambil jarak dan geometri dari rute OSRM yang sama, tanpa penyeberangan feri."""
    url = (
        f"{OSRM_BASE_URL}/{lon1:.6f},{lat1:.6f};{lon2:.6f},{lat2:.6f}"
        "?overview=full&geometries=geojson&steps=true"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "TobaCopilot-M5-RouteGraphBuilder/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
        if payload["code"] != "Ok":
            return None
        route = payload["routes"][0]
        if len(route["legs"]) != 1:
            return None
        steps = route["legs"][0]["steps"]
        if not steps or any(step["mode"] != "driving" for step in steps):
            return None
        geometry = route["geometry"]
        if geometry["type"] != "LineString":
            return None
        points = [(float(lat), float(lon)) for lon, lat in geometry["coordinates"]]
        km = round(float(route["distance"]) / 1000.0, 2)
        if not valid_road_geometry(points, (lat1, lon1), (lat2, lon2), km):
            return None
        return km, polyline.encode(points, precision=6)
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None


def _dijkstra(graph: TobaGraph, source: str) -> dict[str, float]:
    """Hitung jarak terpendek aktual antarsimpul untuk memverifikasi admissibility A*."""
    dist: dict[str, float] = {source: 0.0}
    frontier: list[tuple[float, str]] = [(0.0, source)]
    while frontier:
        cost, node = heapq.heappop(frontier)
        if cost > dist[node]:
            continue
        for neighbor, weight in graph.neighbors(node):
            new_cost = cost + weight
            if new_cost < dist.get(neighbor, math.inf):
                dist[neighbor] = new_cost
                heapq.heappush(frontier, (new_cost, neighbor))
    return dist


def build_route_graph_data(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    output_path: Path = DEFAULT_ROUTE_GRAPH_PATH,
    use_osrm: bool = True,
) -> dict[str, Any]:
    """Bangun artefak data/toba_route_graph.json beserta validasi konektivitas & admissibility."""
    sqlite_coords = _load_sqlite_coordinates(db_path)

    nodes_out: list[dict[str, Any]] = []
    node_map: dict[str, dict[str, Any]] = {}
    for bp in NODE_BLUEPRINTS:
        sq = sqlite_coords.get(bp.sqlite_record_id) if bp.sqlite_record_id else None
        lat = sq["lat"] if sq else bp.fallback_lat
        lon = sq["lon"] if sq else bp.fallback_lon
        coord_source = "sqlite_operational_db" if sq else "geographic_anchor"
        kab = (sq["kabupaten"] if sq and sq.get("kabupaten") else None) or bp.kabupaten
        entry = {
            "node_id": bp.node_id,
            "display_name": bp.display_name,
            "kabupaten": kab,
            "region_group": bp.region_group,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "sqlite_record_id": bp.sqlite_record_id,
            "coordinate_source": coord_source,
            "aliases": list(dict.fromkeys([bp.node_id, bp.node_id.replace("_", " "), bp.display_name, *bp.aliases])),
        }
        nodes_out.append(entry)
        node_map[bp.node_id] = entry

    edges_out: list[dict[str, Any]] = []
    osrm_verified_count = 0
    estimated_count = 0

    # Jalan satu arah dapat mengubah jarak serta lintasan saat perjalanan pulang.
    directions = (
        (a, b, mode)
        for src, dst, mode in EDGE_CORRIDORS
        for a, b in ((src, dst), (dst, src))
    )
    for src, dst, mode in directions:
        n1 = node_map[src]
        n2 = node_map[dst]
        straight_km = _haversine_km(n1["lat"], n1["lon"], n2["lat"], n2["lon"])
        geometry = None
        if mode == "ferry":
            dist_km = round(max(straight_km * 1.12, 1.0), 2)
            verification = "estimated_ferry_crossing"
            estimated_count += 1
        elif use_osrm:
            road = _query_osrm_road(n1["lat"], n1["lon"], n2["lat"], n2["lon"])
            if road is None:
                time.sleep(2.0)
                road = _query_osrm_road(n1["lat"], n1["lon"], n2["lat"], n2["lon"])
            if road is None:
                raise RuntimeError(f"Rute OSRM tidak valid untuk {src} -> {dst}. Graf lama dipertahankan.")
            dist_km, geometry = road
            verification = "osrm_verified_road"
            osrm_verified_count += 1
            time.sleep(1.1)
        else:
            dist_km = round(max(straight_km * 1.35, 0.5), 2)
            verification = "estimated_haversine_scaled"
            estimated_count += 1

        edges_out.append(
            {
                "from": src,
                "to": dst,
                "distance_km": dist_km,
                "haversine_km": round(straight_km, 2),
                "mode": mode,
                "distance_verification": verification,
                **({"polyline6": geometry} if geometry else {}),
            }
        )

    # Validasi topologi graf pada TobaGraph (keterhubungan & admissibility A*).
    graph = TobaGraph()
    for n in nodes_out:
        graph.add_node(n["node_id"], n["lat"], n["lon"])
    for e in edges_out:
        graph.add_edge(e["from"], e["to"], e["distance_km"], bidirectional=False)

    all_ids = [n["node_id"] for n in nodes_out]
    for a in all_ids:
        dists = _dijkstra(graph, a)
        missing = set(all_ids) - set(dists.keys())
        if missing:
            raise RuntimeError(f"Graf diperluas tidak terhubung dari {a}: hilang {sorted(missing)}")
        for b in all_ids:
            h_val = heuristic(graph, a, frozenset([b]))
            if h_val > dists[b] + 1e-6:
                raise RuntimeError(f"Heuristik tidak admissible pada {a}->{b}: h={h_val} > h*={dists[b]}")

    # Uji cepat Parapat -> Bukit_Holbung agar siap demo.
    ucs_sample = uniform_cost_search(graph, "Parapat", ["Bukit_Holbung"], 500.0)
    astar_sample = a_star_search(graph, "Parapat", ["Bukit_Holbung"], 500.0)
    if ucs_sample is None or astar_sample is None or not math.isclose(ucs_sample.g_cost, astar_sample.g_cost, rel_tol=1e-6):
        raise RuntimeError("Validasi Parapat -> Bukit_Holbung gagal antara UCS dan A*.")

    artifact = {
        "schema_version": "2.0",
        "directed": True,
        "road_source": f"{OSRM_BASE_URL} | © OpenStreetMap contributors (ODbL)" if use_osrm else None,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "node_count": len(nodes_out),
        "edge_count": len(edges_out),
        "heuristic_scale_rho": round(graph.min_edge_to_haversine_ratio(), 6),
        "distance_stats": {
            "osrm_verified_road_edges": osrm_verified_count,
            "estimated_edges": estimated_count,
        },
        "sample_validation": {
            "route": "Parapat -> Bukit_Holbung",
            "optimal_km": round(astar_sample.g_cost, 2),
            "path": list(astar_sample.path),
            "astar_expanded": astar_sample.expanded,
            "ucs_expanded": ucs_sample.expanded,
        },
        "nodes": nodes_out,
        "edges": edges_out,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".route_graph_", suffix=".json", dir=str(output_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(artifact, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_path, output_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    return artifact


if __name__ == "__main__":
    result = build_route_graph_data()
    print(
        json.dumps(
            {
                "node_count": result["node_count"],
                "edge_count": result["edge_count"],
                "heuristic_scale_rho": result["heuristic_scale_rho"],
                "distance_stats": result["distance_stats"],
                "sample_validation": result["sample_validation"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
