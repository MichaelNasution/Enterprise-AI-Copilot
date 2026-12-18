"""Visualisasi peta interaktif Folium + OpenStreetMap, metrik A* vs UCS, dan tautan Google Maps (Milestone 5)."""

from __future__ import annotations

import html
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any

import folium

from src.build_operational_db import DEFAULT_DB_PATH
from src.route_graph import get_graph_for_mode


_TEAL = "#2F5E5B"
_TEAL_MID = "#487B77"
_TERRACOTTA = "#9E473D"
_SLATE = "#858279"


def build_google_maps_url(coords: list[dict[str, Any]]) -> str | None:
    """Bangun tautan eksternal Google Maps (tanpa API key) dari daftar titik koordinat."""
    valid = [
        (float(p["lat"]), float(p["lon"]))
        for p in coords
        if p.get("lat") is not None and p.get("lon") is not None
    ]
    if not valid:
        return None
    if len(valid) == 1:
        lat, lon = valid[0]
        return f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}"

    origin = f"{valid[0][0]:.6f},{valid[0][1]:.6f}"
    destination = f"{valid[-1][0]:.6f},{valid[-1][1]:.6f}"
    params: dict[str, str] = {
        "api": "1",
        "origin": origin,
        "destination": destination,
    }
    if len(valid) > 2:
        waypoints = "|".join(f"{lat:.6f},{lon:.6f}" for lat, lon in valid[1:-1])
        params["waypoints"] = waypoints
    return f"https://www.google.com/maps/dir/?{urllib.parse.urlencode(params)}"


def _lookup_coords_from_sqlite(
    record_ids: list[str],
    db_path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Ambil koordinat (lat, lon) dari SQLite read-only untuk item paket M2."""
    clean_ids = [rid for rid in record_ids if rid]
    if not clean_ids:
        return {}
    resolved = (db_path or DEFAULT_DB_PATH).resolve()
    if not resolved.is_file():
        return {}
    placeholders = ", ".join("?" for _ in clean_ids)
    conn = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True, timeout=3.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            f"SELECT record_id, lat, lon, kabupaten, address FROM places WHERE record_id IN ({placeholders})",
            clean_ids,
        ).fetchall()
        return {
            str(r["record_id"]): {
                "lat": float(r["lat"]) if r["lat"] is not None else None,
                "lon": float(r["lon"]) if r["lon"] is not None else None,
                "kabupaten": r["kabupaten"],
                "address": r["address"],
            }
            for r in rows
        }
    finally:
        conn.close()


def extract_map_payload_from_tool(
    tool_name: str,
    structured: dict[str, Any] | None,
    *,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Konversi keluaran terstruktur alat MCP menjadi payload peta untuk Folium."""
    if not structured or structured.get("status") != "ok":
        return None

    if tool_name == "hitung_rute_optimal":
        coords = list(structured.get("lintasan_koordinat") or [])
        if not coords:
            return None
        return {
            "kind": "route",
            "mode_graf_dipakai": structured.get("mode_graf_dipakai", "extended"),
            "algoritma": structured.get("algoritma", "astar"),
            "lintasan": list(structured.get("lintasan") or []),
            "lintasan_teks": structured.get("lintasan_teks", ""),
            "total_jarak_km": structured.get("total_jarak_km"),
            "batas_jarak_km": structured.get("batas_jarak_km"),
            "sisa_batas_km": structured.get("sisa_batas_km"),
            "node_terekspansi": structured.get("node_terekspansi"),
            "waktu_komputasi_ms": structured.get("waktu_komputasi_ms"),
            "skala_heuristik_rho": structured.get("skala_heuristik_rho"),
            "ringkasan_sumber_jarak": structured.get("ringkasan_sumber_jarak") or {},
            "perbandingan_algoritma": structured.get("perbandingan_algoritma") or {},
            "segmen": list(structured.get("segmen") or []),
            "coords": coords,
        }

    if tool_name == "optimasi_paket_wisata":
        paket = structured.get("paket") or {}
        rec_ids = [
            str(detail.get("record_id"))
            for detail in paket.values()
            if isinstance(detail, dict) and detail.get("record_id")
        ]
        coord_map = _lookup_coords_from_sqlite(rec_ids, db_path=db_path)
        pins: list[dict[str, Any]] = []
        for var_name, detail in paket.items():
            if not isinstance(detail, dict):
                continue
            rid = str(detail.get("record_id") or "")
            geo = coord_map.get(rid, {})
            if geo.get("lat") is None or geo.get("lon") is None:
                continue
            pins.append(
                {
                    "node": var_name,
                    "display_name": detail.get("nama", rid),
                    "kategori": var_name,
                    "kabupaten": detail.get("kabupaten") or geo.get("kabupaten") or "Danau Toba",
                    "biaya": detail.get("biaya_dipakai"),
                    "is_umkm": bool(detail.get("is_umkm_indikasi")),
                    "lat": geo["lat"],
                    "lon": geo["lon"],
                }
            )
        if not pins:
            return None
        return {
            "kind": "package",
            "kabupaten": structured.get("kabupaten", "Toba"),
            "total_biaya_estimasi": structured.get("total_biaya_estimasi"),
            "anggaran_rupiah": structured.get("anggaran_rupiah"),
            "nodes_expanded": structured.get("nodes_expanded"),
            "coords": pins,
        }

    if tool_name == "cek_detail_lokasi":
        rec = structured.get("record") or {}
        if rec.get("lat") is None or rec.get("lon") is None:
            return None
        return {
            "kind": "places",
            "title": rec.get("nama", "Lokasi Danau Toba"),
            "coords": [
                {
                    "display_name": rec.get("nama", "-"),
                    "kategori": rec.get("kategori", "-"),
                    "kabupaten": rec.get("kabupaten") or "Danau Toba",
                    "tarif_ringkas": rec.get("tarif_ringkas") or "-",
                    "is_umkm": bool(rec.get("is_umkm_indikasi")),
                    "lat": float(rec["lat"]),
                    "lon": float(rec["lon"]),
                }
            ],
        }

    if tool_name == "cari_katalog_wisata":
        items = structured.get("items") or []
        pins = [
            {
                "display_name": it.get("nama", "-"),
                "kategori": it.get("kategori", "-"),
                "kabupaten": it.get("kabupaten") or "Danau Toba",
                "tarif_ringkas": it.get("tarif_ringkas") or "-",
                "is_umkm": bool(it.get("is_umkm_indikasi")),
                "lat": float(it["lat"]),
                "lon": float(it["lon"]),
            }
            for it in items
            if it.get("lat") is not None and it.get("lon") is not None
        ]
        if not pins:
            return None
        return {
            "kind": "places",
            "title": f"Hasil Katalog ({len(pins)} lokasi berkoordinat)",
            "coords": pins,
        }

    return None


def _wrap_folium_iframe(
    folium_map: folium.Map,
    *,
    fallback_items: list[str] | None = None,
    height_px: int = 350,
) -> str:
    """Bungkus HTML peta Folium di dalam iframe srcdoc ter-escape agar aman di Gradio 6."""
    raw_html = folium_map.get_root().render()
    fallback_list = "".join(
        f"<li>{html.escape(str(item))}</li>" for item in (fallback_items or [])
    )
    fallback_html = (
        "<div id='toba-map-fallback' style='display:none;padding:16px;font:14px/1.5 sans-serif;"
        "color:#293b39;background:#f7f5f0;'>"
        "<b>Peta tidak dapat dimuat, periksa koneksi internet</b>"
        + (f"<ul style='margin:8px 0 0;padding-left:22px;'>{fallback_list}</ul>" if fallback_list else "")
        + "</div>"
    )
    fallback_script = """<script>
(function () {
  function syncMapFallback() {
    var fallback = document.getElementById('toba-map-fallback');
    if (!fallback) return;
    var ready = !!window.L && !!document.querySelector('.leaflet-container');
    fallback.style.display = ready ? 'none' : 'block';
    document.querySelectorAll('.folium-map').forEach(function (map) {
      map.style.display = ready ? '' : 'none';
    });
  }
  window.addEventListener('error', function (event) {
    if (!window.L && event.target && /^(SCRIPT|LINK)$/i.test(event.target.tagName)) {
      setTimeout(syncMapFallback, 0);
    }
  }, true);
  window.addEventListener('load', syncMapFallback);
  setTimeout(syncMapFallback, 12000);
})();
</script>"""
    if "<head>" in raw_html:
        raw_html = raw_html.replace("<head>", "<head>" + fallback_script, 1)
    if "</body>" in raw_html:
        raw_html = raw_html.replace("</body>", fallback_html + "</body>", 1)
    else:
        raw_html += fallback_html + fallback_script
    escaped = html.escape(raw_html, quote=True)
    return (
        "<div class='toba-map-frame'>"
        f'<iframe srcdoc="{escaped}" width="100%" height="{height_px}px" '
        'style="border:none;border-radius:10px;display:block;" '
        'title="Peta Interaktif Kawasan Danau Toba" loading="lazy"></iframe>'
        "</div>"
    )


def _numbered_marker_icon(number: int, color_hex: str) -> folium.DivIcon:
    """Buat penanda bernomor urut kontras tinggi pada peta Folium."""
    return folium.DivIcon(
        html=(
            f"<div style='background:{color_hex};color:#ffffff;font-weight:700;"
            "font-size:12px;width:26px;height:26px;border-radius:50%;display:flex;"
            "align-items:center;justify-content:center;border:2px solid #ffffff;"
            f"box-shadow:0 2px 6px rgba(0,0,0,0.28);'>{number}</div>"
        ),
        icon_size=(26, 26),
        icon_anchor=(13, 13),
    )


def _format_verif_badge(distance_summary: dict[str, Any]) -> str:
    """Susun label asal jarak rute yang jujur antara jarak jalan terverifikasi vs estimasi."""
    osrm_cnt = int(distance_summary.get("segmen_terverifikasi_osrm", 0) or 0)
    osrm_km = float(distance_summary.get("jarak_terverifikasi_osrm_km", 0.0) or 0.0)
    est_cnt = int(distance_summary.get("segmen_estimasi", 0) or 0)
    est_feri_km = float(distance_summary.get("jarak_estimasi_feri_km", 0.0) or 0.0)
    est_lain_km = float(distance_summary.get("jarak_estimasi_lain_km", 0.0) or 0.0)
    est_total_km = round(est_feri_km + est_lain_km, 2)

    parts: list[str] = []
    if osrm_cnt > 0:
        parts.append(
            f"<span class='toba-badge toba-badge-verified'>Jarak jalan OSRM (lokal): "
            f"{osrm_cnt} ruas ({osrm_km:.2f} km)</span>"
        )
    if est_cnt > 0:
        parts.append(
            f"<span class='toba-badge toba-badge-est'>Estimasi penyeberangan feri: "
            f"{est_cnt} ruas ({est_total_km:.2f} km)</span>"
        )
    return " ".join(parts)


def render_toba_map_html(
    map_payload: dict[str, Any] | None,
    *,
    graph_mode: str = "extended",
) -> tuple[str, str]:
    """Hasilkan HTML iframe Folium dan kartu metrik rute / perbandingan A* vs UCS."""
    if map_payload is None:
        selected_mode = "m1_baseline" if graph_mode == "m1_baseline" else "extended"
        graph, node_meta, _ = get_graph_for_mode(selected_mode)
        fmap = folium.Map(location=[2.56, 98.84], zoom_start=9, tiles="OpenStreetMap")
        for nid, meta in node_meta.items():
            lat, lon = graph.coordinates[nid]
            popup_html = (
                f"<b>{html.escape(meta.display_name)}</b><br>"
                f"Kabupaten: {html.escape(meta.kabupaten)}<br>"
                f"Simpul Graf: <code>{html.escape(nid)}</code>"
            )
            folium.CircleMarker(
                location=[lat, lon],
                radius=6,
                color=_TEAL,
                fill=True,
                fill_color=_TEAL,
                fill_opacity=0.88,
                tooltip=html.escape(meta.display_name),
                popup=folium.Popup(popup_html, max_width=240),
            ).add_to(fmap)

        mode_label = (
            "Graf Diperluas 18 Simpul (Koordinat SQLite + Jarak OSRM/Feri Lokal)"
            if selected_mode == "extended"
            else "Graf Baseline M1 (7 Simpul)"
        )
        summary_html = (
            "<div class='toba-metrics-card'>"
            "<div class='toba-metrics-title'>Peta Jaringan Destinasi Danau Toba</div>"
            f"<p class='toba-metrics-sub'>Menampilkan <b>{len(node_meta)} simpul</b> pada "
            f"<b>{html.escape(mode_label)}</b>. Ajukan pertanyaan rute (mis. <i>Parapat ke Bukit Holbung</i>) "
            "atau paket/lokasi wisata untuk memvisualisasikan lintasan optimal A*/UCS dan pin destinasi.</p>"
            "</div>"
        )
        fallback_items = [meta.display_name for meta in node_meta.values()]
        return _wrap_folium_iframe(fmap, fallback_items=fallback_items), summary_html

    kind = map_payload.get("kind")
    coords = list(map_payload.get("coords") or [])
    gmaps_url = build_google_maps_url(coords)

    if kind == "route":
        valid_pts = [(float(c["lat"]), float(c["lon"])) for c in coords]
        center = valid_pts[len(valid_pts) // 2] if valid_pts else (2.56, 98.84)
        fmap = folium.Map(location=center, zoom_start=10, tiles="OpenStreetMap")

        mode_graf = map_payload.get("mode_graf_dipakai", graph_mode)
        segments = map_payload.get("segmen") or []
        # Geometri tetap lokal agar ribuan titik tidak masuk ke konteks model.
        edges = {}
        if mode_graf == "extended" and segments:
            _, _, edges = get_graph_for_mode("extended")
        drawn = 0
        bounds = list(valid_pts)
        for seg, start, end in zip(segments, coords, coords[1:]):
            src, dst = start.get("node"), end.get("node")
            edge = edges.get((src, dst))
            if (
                not edge
                or not edge.road_points
                or seg.get("geometri_jalan_tersedia") is False
                or (seg.get("from"), seg.get("to")) != (src, dst)
                or seg.get("mode") != "road"
                or seg.get("distance_verification") != "osrm_verified_road"
                or seg.get("distance_km") != edge.distance_km
            ):
                continue
            tooltip = f"{src.replace('_', ' ')} → {dst.replace('_', ' ')} · {edge.distance_km:.2f} km (OSRM)"
            folium.PolyLine(
                locations=edge.road_points, color=_TEAL, weight=5, opacity=0.9,
                smooth_factor=0, tooltip=html.escape(tooltip),
            ).add_to(fmap)
            bounds.extend(edge.road_points)
            drawn += 1

        notes = []
        if drawn:
            notes.append("Garis biru mengikuti jalan pada data OSRM lokal hingga akses kendaraan terdekat.")
        if mode_graf == "m1_baseline":
            notes.append("Graf contoh M1 hanya menampilkan pin simulasi. Jarak dan lokasi tidak untuk navigasi.")
        elif drawn < len(coords) - 1:
            notes.append("Ruas tanpa data lintasan tidak digambar.")
            if any(seg.get("mode") == "ferry" for seg in segments):
                notes.append("Jarak feri adalah estimasi. Konfirmasi pelabuhan dan jadwal sebelum berangkat.")

        for idx, pt in enumerate(coords, 1):
            is_start = idx == 1
            is_end = idx == len(coords)
            badge_color = _TERRACOTTA if is_end else (_TEAL if is_start else _TEAL_MID)
            role_txt = "Titik Awal" if is_start else ("Tujuan Akhir" if is_end else f"Transit #{idx}")
            popup_html = (
                f"<b>{idx}. {html.escape(str(pt.get('display_name', pt.get('node', '-'))))}</b><br>"
                f"Peran: {role_txt}<br>"
                f"Kabupaten: {html.escape(str(pt.get('kabupaten', '-')))}"
            )
            folium.Marker(
                location=[float(pt["lat"]), float(pt["lon"])],
                icon=_numbered_marker_icon(idx, badge_color),
                tooltip=html.escape(f"{idx}. {pt.get('display_name', pt.get('node', '-'))}"),
                popup=folium.Popup(popup_html, max_width=240),
            ).add_to(fmap)

        if len(valid_pts) >= 2:
            lats, lons = zip(*bounds)
            fmap.fit_bounds([(min(lats), min(lons)), (max(lats), max(lons))], padding=(28, 28))

        algo = str(map_payload.get("algoritma", "astar")).upper()
        algo_label = "A* (Haversine Optimal)" if algo == "ASTAR" else "UCS (Uniform Cost Search)"
        total_km = map_payload.get("total_jarak_km", "-")
        compute_ms = map_payload.get("waktu_komputasi_ms", "-")
        expanded = map_payload.get("node_terekspansi", "-")
        rho = map_payload.get("skala_heuristik_rho", "-")
        path_text = html.escape(str(map_payload.get("lintasan_teks") or ""))
        summary = map_payload.get("ringkasan_sumber_jarak") or {}
        verif_badges = _format_verif_badge(summary)
        total_label = "Estimasi Total Jarak" if summary.get("segmen_estimasi") else "Total Jarak"

        comp = map_payload.get("perbandingan_algoritma") or {}
        astar_info = comp.get("astar") or {}
        ucs_info = comp.get("ucs") or {}
        red_pct = comp.get("node_reduction_pct", 0.0)
        comp_html = ""
        if astar_info.get("feasible") and ucs_info.get("feasible"):
            comp_html = (
                "<div style='overflow-x:auto;'>"
                "<table class='toba-comp-table'>"
                "<thead><tr><th>Algoritma</th><th>Jarak</th><th>Node</th><th>Waktu</th></tr></thead>"
                "<tbody>"
                f"<tr class='{'toba-active-row' if algo == 'ASTAR' else ''}'>"
                f"<td><b>A* (Admissible &rho;={rho})</b></td>"
                f"<td>{astar_info['total_jarak_km']} km</td>"
                f"<td>{astar_info['node_terekspansi']}</td>"
                f"<td>{astar_info['waktu_ms']} ms</td></tr>"
                f"<tr class='{'toba-active-row' if algo == 'UCS' else ''}'>"
                f"<td><b>UCS (Uniform Cost)</b></td>"
                f"<td>{ucs_info['total_jarak_km']} km</td>"
                f"<td>{ucs_info['node_terekspansi']}</td>"
                f"<td>{ucs_info['waktu_ms']} ms</td></tr>"
                "</tbody></table>"
                "</div>"
                f"<div class='toba-comp-note'>A* dan UCS menemukan jarak optimal identik; "
                f"A* menghemat ekspansi ruang keadaan sebesar <b>{red_pct}%</b>.</div>"
            )

        gmaps_btn = (
            f"<a class='toba-gmaps-btn toba-gmaps-btn-full' href='{html.escape(gmaps_url, quote=True)}' "
            "target='_blank' rel='noopener noreferrer'>Buka di Google Maps</a>"
            if gmaps_url
            else ""
        )

        metrics_html = (
            "<div class='toba-metrics-card'>"
            "<div class='toba-metrics-header'>"
            "<div><div class='toba-metrics-title'>Ringkasan Rute Perjalanan</div>"
            f"<div class='toba-route-path'>{path_text.replace('_', ' ').replace('->', '·').replace('→', '·')}</div></div>"
            "</div>"
            "<div class='toba-kpi-grid'>"
            f"<div class='toba-kpi'><span>{total_label}</span><b>{total_km} km</b></div>"
            f"<div class='toba-kpi'><span>Algoritma</span><b>{html.escape(algo_label)}</b></div>"
            f"<div class='toba-kpi'><span>Waktu Komputasi</span><b>{compute_ms} ms</b></div>"
            f"<div class='toba-kpi'><span>Simpul Diperiksa</span><b>{expanded} simpul</b></div>"
            "</div>"
            f"<div class='toba-badge-row'>{verif_badges}</div>"
            f"{comp_html}"
            f"<div class='toba-illustration-note'>{' '.join(notes)}</div>"
            f"{gmaps_btn}"
            "</div>"
        )
        fallback_items = [
            str(name).replace("_", " ")
            for name in (map_payload.get("lintasan") or [])
        ] or [
            str(point.get("display_name", point.get("node", "-")))
            for point in coords
        ]
        return _wrap_folium_iframe(fmap, fallback_items=fallback_items), metrics_html

    # Package M2 atau Places dari SQLite
    valid_pts = [(float(c["lat"]), float(c["lon"])) for c in coords]
    center = valid_pts[0] if valid_pts else (2.56, 98.84)
    fmap = folium.Map(location=center, zoom_start=11, tiles="OpenStreetMap")

    for idx, pt in enumerate(coords, 1):
        is_umkm = bool(pt.get("is_umkm"))
        badge_color = _TERRACOTTA if is_umkm else _TEAL
        extra_line = (
            f"Biaya snapshot: Rp{int(pt['biaya']):,}".replace(",", ".")
            if pt.get("biaya") is not None
            else f"Tarif: {html.escape(str(pt.get('tarif_ringkas', '-')))}"
        )
        popup_html = (
            f"<b>{idx}. {html.escape(str(pt.get('display_name', '-')))}</b><br>"
            f"Kategori: {html.escape(str(pt.get('kategori', '-')))}<br>"
            f"Kabupaten: {html.escape(str(pt.get('kabupaten', '-')))}<br>"
            f"{extra_line}"
            + ("<br><b>Indikasi UMKM</b>" if is_umkm else "")
        )
        folium.Marker(
            location=[float(pt["lat"]), float(pt["lon"])],
            icon=_numbered_marker_icon(idx, badge_color),
            tooltip=html.escape(str(pt.get("display_name", "-"))),
            popup=folium.Popup(popup_html, max_width=250),
        ).add_to(fmap)

    if len(valid_pts) >= 2:
        fmap.fit_bounds(valid_pts, padding=(28, 28))

    gmaps_btn = (
        f"<a class='toba-gmaps-btn toba-gmaps-btn-full' href='{html.escape(gmaps_url, quote=True)}' "
        "target='_blank' rel='noopener noreferrer'>Buka di Google Maps</a>"
        if gmaps_url
        else ""
    )

    if kind == "package":
        total_biaya = map_payload.get("total_biaya_estimasi")
        anggaran = map_payload.get("anggaran_rupiah")
        nodes_exp = map_payload.get("nodes_expanded")
        biaya_txt = f"Rp{int(total_biaya):,}".replace(",", ".") if total_biaya is not None else "-"
        angg_txt = f"Rp{int(anggaran):,}".replace(",", ".") if anggaran is not None else "-"
        metrics_html = (
            "<div class='toba-metrics-card'>"
            "<div class='toba-metrics-header'>"
            f"<div><div class='toba-metrics-title'>Peta Paket Wisata ({html.escape(str(map_payload.get('kabupaten', 'Toba')))})</div>"
            f"<div class='toba-metrics-sub'>Menampilkan {len(coords)} titik lokasi paket terpilih (penanda terakota: indikasi UMKM).</div></div>"
            "</div>"
            "<div class='toba-kpi-grid'>"
            f"<div class='toba-kpi'><span>Estimasi Total Biaya</span><b>{biaya_txt}</b></div>"
            f"<div class='toba-kpi'><span>Batas Anggaran</span><b>{angg_txt}</b></div>"
            f"<div class='toba-kpi'><span>Node Evaluasi Paket</span><b>{nodes_exp}</b></div>"
            "</div>"
            f"{gmaps_btn}"
            "</div>"
        )
    else:
        title = html.escape(str(map_payload.get("title") or "Lokasi Wisata Danau Toba"))
        metrics_html = (
            "<div class='toba-metrics-card'>"
            "<div class='toba-metrics-header'>"
            f"<div><div class='toba-metrics-title'>{title}</div>"
            f"<div class='toba-metrics-sub'>Menampilkan {len(coords)} titik koordinat dari snapshot dataset SQLite.</div></div>"
            "</div>"
            f"{gmaps_btn}"
            "</div>"
        )

    fallback_items = [
        str(point.get("display_name", "-")) for point in coords
    ]
    return _wrap_folium_iframe(fmap, fallback_items=fallback_items), metrics_html


def render_toba_map_collection_html(
    map_payloads: list[dict[str, Any]],
    *,
    graph_mode: str = "extended",
) -> tuple[str, str]:
    """Renderel seluruh payload peta dalam satu giliran, termasuk beberapa hasil rute."""
    if not map_payloads:
        return render_toba_map_html(None, graph_mode=graph_mode)
    if len(map_payloads) == 1:
        return render_toba_map_html(map_payloads[0], graph_mode=graph_mode)

    map_sections: list[str] = []
    metric_sections: list[str] = []
    for index, payload in enumerate(map_payloads, start=1):
        map_html, metrics_html = render_toba_map_html(payload, graph_mode=graph_mode)
        heading = "Rute" if payload.get("kind") == "route" else "Peta"
        map_sections.append(
            "<section class='toba-turn-map'>"
            f"<h3>{heading} {index}</h3>{map_html}</section>"
        )
        metric_sections.append(
            "<section class='toba-turn-map-metrics'>"
            f"<h3>{heading} {index}</h3>{metrics_html}</section>"
        )
    return "\n".join(map_sections), "\n".join(metric_sections)
