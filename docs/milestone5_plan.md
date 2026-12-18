# Master Plan & Blueprint Teknis Milestone 5 (W13): Toba Copilot

- **Mata Kuliah**: 10S3001 Kecerdasan Buatan (+P) | Semester Gasal 2026/2027
- **Judul Tugas**: Purwarupa Antarmuka Web Interaktif Berbasis Gradio & Integrasi Sistem
- **Bobot Penilaian**: 6.0% Komponen Proyek (1.8% Nilai Akhir Semester)
- **Dosen Pengampu**: Samuel Indra Gunawan Situmeang, S.T.I., M.Sc.
- **Branch Kerja**: `milestone-5`
- **Runtime Terverifikasi**: Python 3.11+, `gradio 6.27.0`, `gradio_client 2.7.0`, `fastmcp 4.0.4`, `google-genai 2.24.0`, `folium`
- **Rujukan Resmi**: [Modul T05](../milestone_modul_document/T05_Milestone5_Interactive_Web_Dashboard.pdf) · [Petunjuk Proyek Akhir](../milestone_modul_document/Petunjuk_Pengerjaan_Proyek_Akhir.pdf) · Materi Kuliah [W12](../scratch/certan_materials/12-context_engineering_session_dan_agent_memory.pdf), [W13](../scratch/certan_materials/13-perancangan_antarmuka_web_sistem_cerdas_gradio.pdf), [W14](../scratch/certan_materials/14-kualitas_agen_agentops_dan_etika_tata_kelola_ai.pdf), [W15](../scratch/certan_materials/15-showcase_proyek_akhir_dan_live_demo_guideline.pdf)

---

## 1. Tujuan & Pemetaan Rubrik T05 (Target Skor 100)

| Komponen Rubrik | Bobot | Target Skor 100 | Realisasi Teknis |
|---|---:|---|---|
| **Desain Interaksi Human-AI & UX** | **30%** | Elegan, estetis, responsif, intuitif bagi pengguna bisnis, dan menerapkan *human-agency* sempurna. | Tema **Toba Lake & Ulos Editorial** (*Warm Stone* `#F7F6F2`, *Deep Lake Teal* `#0F5C6E`, aksen tunggal *Ulos Terracotta* `#B44332`, adaptif dark mode). Layout **Sidebar lipat + Split-View 2 Kolom**. Kendali **Mode Otomatis** & **Mode Konfirmasi** (HITL), tombol **Henti**, **Reset**, pilihan algoritma **A\*** vs **UCS**, serta mode **Full Agent (Online)** vs **RAG-Only (Offline)**. |
| **Kelengkapan Fitur Cerdas & Transparansi** | **40%** | Chat, streaming respons, sitasi grounding interaktif, accordion thought trace, status alat MCP 100%. | **Hybrid streaming** (*real-time event streaming* untuk langkah agen/alat + *verified response streaming* pasca-audit sitasi & sanitasi), `gr.Accordion` + `<details>` `Thought Trace`, kartu sitasi `html.escape` anti-XSS, indikator status 4 alat FastMCP + RAG, peta interaktif **Folium + OpenStreetMap** (graf diperluas 18 simpul dengan **Bukit Holbung** & koreksi **Bukit Pahoda di Balige**), perbandingan langsung **A\* vs UCS**, tab **Statistik**, tautan **Buka di Google Maps**, dan 10 metrik **Observability** aktual. |
| **Stabilitas Integrasi End-to-End** | **30%** | Integrasi frontend ke LLM, ChromaDB, dan MCP kokoh, tanpa lag berlebih, bebas *unhandled exception*. | `ManagedMCPService` (`asyncio.Lock` + auto-reconnect), `demo.queue(max_size=20, default_concurrency_limit=2)`, isolasi sesi penuh di `gr.State`, sanitasi galat tanpa bocor path OS/API key, dan strategi pengujian hibrid **Offline (pytest Tingkat 1–3)** + **Online (9 skenario Gemini API asli)**. |

---

## 2. Prioritas Fitur & Kontrak Strategis

1. **P0 (Wajib):** Chat multi-turn terisolasi (`gr.State`), hybrid streaming, accordion `Thought Trace` (`<details>`), panel `Grounding Citations` anti-XSS, indikator status alat MCP, dan HITL gabungan (**Mode Otomatis** & **Mode Konfirmasi**).
2. **P1 (Direkomendasikan):** Graf rute diperluas **18 simpul** di `data/toba_route_graph.json` (mempertahankan `search.py::build_toba_graph()` 7 simpul M1 tetap utuh), peta Folium + OSM dengan label eksplisit jarak terverifikasi OSRM vs estimasi & ilustrasi topologi graf M1, komparasi langsung **A\* vs UCS**, serta tab Statistik 404 record SQLite.
3. **P2 (Pelengkap):** Tautan eksternal **Buka di Google Maps** tanpa API berbayar.

---

## 3. Strategi Pengujian Hibrid (Offline & Online) & Observability

### A. Offline Testing (`uv run --locked pytest -q -ra`)
- Seluruh 114 tes baseline M1–M4 tetap lulus tanpa regresi.
- Pengujian M5 memakai `FakeGenAIClient` dan FastMCP in-memory (`-m 'not online'` aktif default di `pyproject.toml`), mencakup:
  - Tingkat 1: Unit presenter (`<details>`, XSS `html.escape`, sanitasi path OS), graf rute 18 simpul & admissibility all-pairs, peta Folium, statistik, hybrid streaming `yield`, checkpoint HITL Setujui/Batal, pemulihan galat Gemini, guardrail prompt injection.
  - Tingkat 2: Startup server HTTP (`launch(prevent_thread_lock=True)` -> HTTP 200).
  - Tingkat 3: Isolasi 2 sesi paralel via `gradio_client` (Sesi B tidak bisa melihat riwayat atau menyetujui aksi HITL tertunda milik Sesi A).

### B. Online Testing (`uv run --locked pytest -m online -v -s` / `analysis/evaluate_m5_online.py`)
- Menggunakan Gemini API asli dari `.env`, FastMCP `stdio` asli, ChromaDB, SQLite, dan algoritma M1/M2.
- Menjalankan smoke test konektivitas (`analysis/m5_gemini_smoke_test.json`) lalu **9 skenario wajib** (`M5-01` s.d. `M5-09`): RAG+sitasi, MCP destinasi, optimasi paket CSP M2, rute `Parapat -> Bukit Holbung`, komparasi A\* vs UCS, multi-turn, HITL Mode Konfirmasi (Setujui & Batal), out-of-domain, dan pemulihan saat Gemini tidak tersedia.
- Menyimpan bukti terpisah ke `analysis/m5_online_eval.json`, `analysis/m5_online_eval_summary.csv`, dan `analysis/m5_online_eval_report.md` tanpa menimpa artefak M4.

### C. 10 Metrik Observability Aktual pada Dashboard
1. Model Gemini (diminta & versi aktual)
2. Status konektivitas Gemini, MCP, dan RAG
3. Input tokens, output tokens, dan total tokens
4. Total response time (`ms`)
5. Time to first agent event (`ttfe_ms`)
6. Time to first verified response (`ttfvr_ms`)
7. Jumlah pemanggilan LLM & MCP tools (+ RAG calls)
8. Jumlah langkah ReAct
9. Status verifikasi sitasi & presisi sitasi
10. Trace ID
