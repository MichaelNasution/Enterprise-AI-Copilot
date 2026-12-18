"""Unit test graf rute diperluas 18 simpul, admissibility all-pairs, dan MCP rute M5."""

from __future__ import annotations

import asyncio
import heapq
import io
import json
import math
from pathlib import Path
from typing import Any

import fastmcp
import polyline
import pytest

from mcp_server import mcp
from search import a_star_search, heuristic, uniform_cost_search
from src.build_operational_db import build_operational_db
from src.build_route_graph import DEFAULT_ROUTE_GRAPH_PATH, _query_osrm_road, build_route_graph_data
from src.route_graph import (
    build_segments_and_provenance,
    compare_route_algorithms,
    get_graph_for_mode,
    load_extended_toba_graph,
    resolve_node_alias,
)


def _dijkstra(graph: Any, source: str) -> dict[str, float]:
    dist = {source: 0.0}
    frontier = [(0.0, source)]
    while frontier:
        cost, node = heapq.heappop(frontier)
        if cost > dist[node]:
            continue
        for neighbor, weight in graph.neighbors(node):
            nc = cost + weight
            if nc < dist.get(neighbor, math.inf):
                dist[neighbor] = nc
                heapq.heappush(frontier, (nc, neighbor))
    return dist


def _extract_payload(result: Any) -> dict[str, Any]:
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


def test_extended_graph_nodes_connectivity_and_pahoda_correction() -> None:
    """Memastikan graf diperluas memiliki 18 simpul, Bukit Holbung, dan Bukit Pahoda di Balige."""
    graph, node_meta, edge_meta = load_extended_toba_graph()
    assert len(node_meta) == 18
    assert "Bukit_Holbung" in node_meta
    assert node_meta["Bukit_Holbung"].kabupaten == "Samosir"
    assert math.isclose(node_meta["Bukit_Holbung"].lat, 2.530534, abs_tol=0.001)

    # Koreksi koordinat Bukit Pahoda ke Toba/Balige (bukan Samosir)
    pahoda = node_meta["Bukit_Pahoda"]
    assert pahoda.kabupaten == "Toba"
    assert pahoda.sqlite_record_id == "76bad4392165d9c922c3"
    assert math.isclose(pahoda.lat, 2.34939, abs_tol=0.001)
    assert math.isclose(pahoda.lon, 99.040284, abs_tol=0.001)

    all_nodes = sorted(graph.coordinates.keys())
    for a in all_nodes:
        dists = _dijkstra(graph, a)
        assert set(dists.keys()) == set(all_nodes), f"Simpul terisolasi dari {a}"
        for b in all_nodes:
            h = heuristic(graph, a, frozenset([b]))
            assert h <= dists[b] + 1e-6


def test_extended_graph_parapat_to_bukit_holbung_astar_matches_ucs() -> None:
    """Memastikan A* dan UCS menghasilkan jarak optimal sama pada Parapat -> Bukit Holbung."""
    graph, node_meta, edge_meta = load_extended_toba_graph()
    comp = compare_route_algorithms(graph, "Parapat", ["Bukit_Holbung"], budget=500.0)
    assert comp["optimal_cost_match"] is True
    assert comp["astar"]["feasible"] is True
    assert comp["ucs"]["feasible"] is True
    assert math.isclose(comp["astar"]["total_jarak_km"], comp["ucs"]["total_jarak_km"], rel_tol=1e-6)
    assert comp["astar"]["node_terekspansi"] <= comp["ucs"]["node_terekspansi"]
    assert comp["astar"]["lintasan"][0] == "Parapat"
    assert comp["astar"]["lintasan"][-1] == "Bukit_Holbung"

    segments, prov = build_segments_and_provenance(tuple(comp["astar"]["lintasan"]), edge_meta)
    assert len(segments) >= 2
    assert prov["segmen_terverifikasi_osrm"] >= 1
    assert prov["segmen_estimasi"] >= 1

    # Alias manusiawi tetap dikenali
    assert resolve_node_alias("Bukit Holbung", list(node_meta.keys()), node_meta) == "Bukit_Holbung"
    assert resolve_node_alias("Pantai Lumban Bul-bul", list(node_meta.keys()), node_meta) == "Pantai_Lumban_Bulbul"


def test_builder_offline_fallback_works_without_network(tmp_path: Path) -> None:
    """Memastikan pembangun graf tetap bisa membangun JSON deterministik tanpa koneksi OSRM."""
    out_file = tmp_path / "route_graph.json"
    db_path = tmp_path / "toba.db"
    build_operational_db(db_path=db_path)
    artifact = build_route_graph_data(db_path=db_path, output_path=out_file, use_osrm=False)
    assert out_file.is_file()
    assert artifact["node_count"] == 18
    assert artifact["distance_stats"]["osrm_verified_road_edges"] == 0
    assert artifact["distance_stats"]["estimated_edges"] == artifact["edge_count"]
    _, _, edges = load_extended_toba_graph(out_file)
    assert not any(edge.road_points for edge in edges.values())


def test_local_road_geometry_is_directional_and_separate_from_tool_data() -> None:
    graph, _, edges = load_extended_toba_graph()
    assert len(edges) == 50
    for (src, dst), edge in edges.items():
        assert (dst, edge.distance_km) in graph.neighbors(src)
        assert bool(edge.road_points) == (edge.mode == "road")
    outward = edges["Parapat", "Ajibata"]
    inward = edges["Ajibata", "Parapat"]
    assert outward.distance_km != inward.distance_km
    assert outward.road_points != inward.road_points[::-1]
    segments, _ = build_segments_and_provenance(("Ajibata", "Parapat", "Tomok"), edges)
    assert [s["geometri_jalan_tersedia"] for s in segments] == [True, False]
    assert "polyline6" not in segments[0] and "road_points" not in segments[0]


@pytest.mark.parametrize("bad_shape", ["?", "", None])
def test_missing_or_broken_geometry_does_not_create_a_line(tmp_path: Path, bad_shape: str | None) -> None:
    artifact = json.loads(DEFAULT_ROUTE_GRAPH_PATH.read_text(encoding="utf-8"))
    edge = artifact["edges"][0]
    edge["polyline6"] = bad_shape
    output = tmp_path / "graph.json"
    output.write_text(json.dumps(artifact), encoding="utf-8")
    _, _, edges = load_extended_toba_graph(output)
    assert not edges[edge["from"], edge["to"]].road_points


def test_failed_osrm_refresh_keeps_existing_graph(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    output = tmp_path / "graph.json"
    output.write_text("original", encoding="utf-8")
    monkeypatch.setattr("src.build_route_graph._query_osrm_road", lambda *args: None)
    monkeypatch.setattr("src.build_route_graph.time.sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="OSRM"):
        build_route_graph_data(db_path=tmp_path / "missing.db", output_path=output)
    assert output.read_text(encoding="utf-8") == "original"


def test_osrm_road_requires_driving_steps_and_matching_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    coords = [[98.86, 2.65], [98.86, 2.655], [98.855, 2.655]]
    route = {
        "distance": 1111,
        "legs": [{"steps": [{"mode": "driving"}]}],
        "geometry": {"type": "LineString", "coordinates": coords},
    }

    def response(req, timeout):
        assert "overview=full" in req.full_url and "steps=true" in req.full_url
        stream = io.BytesIO(json.dumps({"code": "Ok", "routes": [route]}).encode())
        stream.status = 200
        return stream

    monkeypatch.setattr("src.build_route_graph.urllib.request.urlopen", response)
    endpoints = (2.65, 98.86, 2.655, 98.855)
    road = _query_osrm_road(*endpoints)
    assert road is not None and road[0] == 1.11
    assert polyline.decode(road[1], precision=6) == [(lat, lon) for lon, lat in coords]
    route["legs"][0]["steps"].append({"mode": "ferry"})
    assert _query_osrm_road(*endpoints) is None
    route["legs"][0]["steps"].pop()
    route["distance"] = 43000
    assert _query_osrm_road(*endpoints) is None
    coords.pop(1)
    route["distance"] = 786
    assert _query_osrm_road(*endpoints) is None


def test_mcp_hitung_rute_optimal_extended_and_auto_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Memastikan MCP hitung_rute_optimal mendukung Parapat -> Bukit Holbung dan mode m1_baseline."""
    db_path = tmp_path / "toba.db"
    build_operational_db(db_path=db_path)
    monkeypatch.setenv("TOBA_OPERATIONAL_DB", str(db_path))

    async def _run() -> None:
        async with fastmcp.Client(mcp) as client:
            res = await client.call_tool(
                "hitung_rute_optimal",
                {
                    "titik_awal": "Parapat",
                    "daftar_tujuan": ["Bukit Holbung"],
                    "algoritma": "astar",
                    "mode_graf": "auto",
                },
            )
            assert res.is_error is False
            payload = _extract_payload(res)
            assert payload["status"] == "ok"
            assert payload["mode_graf_dipakai"] == "extended"
            assert payload["lintasan"][0] == "Parapat"
            assert payload["lintasan"][-1] == "Bukit_Holbung"
            assert len(payload["lintasan_koordinat"]) == len(payload["lintasan"])
            assert payload["perbandingan_algoritma"]["optimal_cost_match"] is True
            assert payload["waktu_komputasi_ms"] >= 0.0

            # Mode extended untuk Bukit Pahoda menggunakan koordinat Balige yang sudah dikoreksi
            pahoda_res = await client.call_tool(
                "hitung_rute_optimal",
                {
                    "titik_awal": "Balige",
                    "daftar_tujuan": ["Bukit Pahoda"],
                    "mode_graf": "extended",
                },
            )
            assert pahoda_res.is_error is False
            pahoda_payload = _extract_payload(pahoda_res)
            assert pahoda_payload["mode_graf_dipakai"] == "extended"
            end_coord = pahoda_payload["lintasan_koordinat"][-1]
            assert end_coord["kabupaten"] == "Toba"
            assert math.isclose(end_coord["lat"], 2.34939, abs_tol=0.001)

    asyncio.run(_run())
