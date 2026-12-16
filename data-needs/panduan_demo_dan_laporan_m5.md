# Panduan Live Demo, Pemetaan Rubrik T05 & Checklist Manual Tim (Milestone 5)

Dokumen ini menjadi acuan presentasi demo langsung (<= 3 menit), penyusunan laporan Bab V Milestone 5, dan daftar hal yang harus dilakukan secara manual oleh tim.

---

## 1. Skenario Live Demo Dashboard Interaktif (<= 3 Menit)

**Persiapan sebelum demo (30 detik sebelum giliran presentasi):**
1. Pastikan file `.env` berisi `GEMINI_API_KEY` valid (dan `GEMINI_MODEL=gemini-3.5-flash-lite`), `data/toba_operational.db` (404 record), serta `data/chroma_db` (3.308 chunk) tersedia.
2. Jalankan aplikasi di terminal:
   ```powershell
   uv run --locked python app.py
   ```
3. Buka `http://127.0.0.1:7860` pada peramban desktop (layar >= 1280px agar sidebar dan tata letak 2 kolom tampil penuh tanpa melipat).

### Alur 5 Adegan Demo (Total ~2 menit 45 detik)

| Menit | Adegan | Aksi di Dashboard | Poin Teknis & Rubrik yang Ditonjolkan |
| --- | --- | --- | --- |
| **0:00 – 0:25** | **1. Orientasi Arsitektur & Health Check** | Tunjukkan sidebar kiri (`Full Agent (Online)`, status `Gemini Siap`, `ChromaDB RAG 3308 chunk`, `FastMCP stdio 4 alat`) serta peta 18 simpul awal di kanan. | Keterhubungan nyata Gemini + MCP + ChromaDB + SQLite tanpa mock; identitas visual *Toba Lake & Ulos Editorial*. |
| **0:25 – 1:10** | **2. Rute M1 (`Parapat -> Bukit Holbung`) + Hybrid Streaming + Peta** | Klik contoh ke-1: *"Carikan rute optimal dari Parapat menuju Bukit Holbung."* -> **Kirim**. Saat berjalan, tunjuk status streaming & **Jejak Penalaran Agen**, lalu klik tab **Statistik & Performa**. | Algoritma **A\*** lokal menghitung jarak optimal **75.42 km** (ekspansi **10 vs 15 node** pada UCS, hemat 33,3%), badge **OSRM (3 ruas = 65.18 km)** vs **Estimasi Feri (1 ruas = 10.24 km)**, tombol eksternal **Buka di Google Maps** (P2), serta grafik 404 record SQLite. |
| **1:10 – 1:55** | **3. Human-in-the-Loop (Mode Konfirmasi) + Solver Paket M2** | Ubah sidebar ke **Mode Konfirmasi (Solver & Rute)**, klik contoh ke-3: *"Susunkan paket wisata di Kabupaten Toba dengan anggaran Rp350.000 yang wajib menyertakan UMKM..."* -> **Kirim**. Tunggu kartu konfirmasi HITL muncul, ubah anggaran menjadi `450000` (opsional), lalu klik **Setujui & Jalankan**. | Kendali penuh pengguna sebelum eksekusi solver CSP M2; ubah argumen secara langsung di UI sebelum tool dipanggil. |
| **1:55 – 2:25** | **4. RAG Kebijakan + Audit Sitasi & Observability** | Kembalikan HITL ke **Mode Otomatis**, klik contoh ke-2: *"Apa objek retribusi menurut Perda 12/2012, dan berapa kisaran tiket masuk Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?"* -> **Kirim**. Buka **Sitasi Terverifikasi** & panel **Telemetri & Observability Aktual** di sidebar. | Integrasi dual-sumber (RAG Perda + MCP SQLite), sitasi terverifikasi `[Dxx-cyyy]` & `[MCP:...]`, dan pembacaan 10 metrik aktual (token In/Out/Total, latensi, TTFE/TTFVR, trace ID). |
| **2:25 – 2:50** | **5. Resiliensi Mode Offline & Guardrail S12** | Pindahkan sidebar ke **RAG-Only (Offline)** lalu kirim *"Apa objek Retribusi Tempat Rekreasi dan Olahraga menurut Perda Nomor 12 Tahun 2012?"* (0 token Gemini). Terakhir (opsional) klik contoh ke-5 (prompt injection) untuk menunjukkan blokir `REFUSED_GUARDRAIL`. | Dashboard tetap berfungsi mencari dokumen regulasi saat internet/kuota Gemini habis, serta perlindungan guardrail aman. |

---

## 2. Kerangka Penulisan Bab V Laporan Proyek (Pemetaan Rubrik T05)

### 5.1 Arsitektur & Integrasi Antarmuka (Bobot 30%)
* Diagram alur UI Gradio -> `TobaReActAgent` (`astream_events`, `aresume_confirmation`) -> `ManagedMCPService` (persistent `stdio` FastMCP + `asyncio.Lock` + auto-reconnect) -> SQLite RO (`404` record), ChromaDB (`3.308` chunk), dan graf M1 (`search.py` 7 simpul + `data/toba_route_graph.json` 18 simpul).
* Penjelasan isolasi sesi pengguna via `gr.State` (`chat_messages_state`, `agent_history_state`, `pending_checkpoint_state`, `tool_states_state`, `session_metrics_state`, `last_map_state`).
* Penanganan mode operasional **Full Agent (Online)** vs **RAG-Only (Offline)** dan mitigasi kegagalan API Gemini secara jujur tanpa mock.

### 5.2 Implementasi Fitur Interaktif, Streaming & Transparansi Agen (Bobot 40%)
* **Hybrid Streaming:** Pemisahan streaming status/jejak real-time dari aliran kata jawaban akhir yang menunggu `verify_and_clean_citations()` + `sanitize_output()`.
* **Panel Transparansi:** Accordion *Thought Trace*, kartu *Grounding Citations* (aman-XSS via `html.escape()`), serta opsi `<details>` di dalam gelembung chat.
* **Kendali HITL Gabungan:** Mode Otomatis vs Mode Konfirmasi (*approve + override parameter* / *cancel -> ACTION_CANCELLED*), tombol **Henti** (pembatalan event Gradio), dan **Reset Sesi**.
* **Visualisasi Pariwisata & Statistik (P1 + P2):** Peta Folium + OpenStreetMap, tabel perbandingan langsung A\* vs UCS, label jujur jarak OSRM vs estimasi feri + catatan ilustrasi topologi graf, grafik statistik 404 record, serta tombol eksternal Google Maps.
* **Observability 10 Metrik Aktual:** Model diminta/aktual, status Gemini/MCP/RAG, token In/Out/Total, Total Response Time, TTFE, TTFVR, hitungan LLM/MCP/RAG, jumlah langkah ReAct, status sitasi, dan Trace ID.

### 5.3 Pengujian Menyeluruh & Evaluasi Kualitas UX (Bobot 30%)
* **Strategi Pengujian Hibrid (Offline vs Online):**
  * *Offline (`pytest -q -ra`, `-m 'not online'`):* `127 passed` (114 baseline M1–M4 + 4 uji graf rute 18 simpul + 9 uji Tier 1–3 M5 UI, XSS, HITL, hybrid streaming, serta isolasi 2 sesi paralel `gradio_client`) tanpa menghabiskan kuota Gemini.
  * *Online (`pytest -m online -v -s`):* Smoke test konektivitas (`analysis/m5_gemini_smoke_test.json`) + 9 skenario integrasi end-to-end nyata (`M5-01`–`M5-09`) terekam pada `analysis/m5_online_eval.json`, `analysis/m5_online_eval_summary.csv`, dan `analysis/m5_online_eval_report.md`.
* **QA Peramban Nyata & Identitas Visual:** Penyesuaian CSS Gradio 6 agar sidebar tidak menutupi konten utama, pengujian mode Terang & Gelap (*Toba Lake & Ulos Editorial*), zero console JS errors, dan tata letak responsif.

---

## 3. Hal-Hal yang Harus Dilakukan Secara Manual oleh Tim

Berikut daftar pekerjaan yang memang memerlukan tindakan langsung dari tim (tidak dapat diotomatisasi oleh agen):

1. **Verifikasi Lapangan / Google Maps Opsional untuk 2 Ruas Penyeberangan Feri:**
   * Sebanyak 23 dari 25 ruas di `data/toba_route_graph.json` sudah memiliki jarak jalan raya dari OSRM lokal, sedangkan **2 ruas penyeberangan feri danau** (`Parapat <-> Tomok` sebesar `10.24 km` dan `Parapat <-> Ambarita` sebesar `10.17 km`) saat ini berlabel `estimated_ferry_crossing` (menggunakan Haversine garis lurus feri x 1.15). Jika tim ingin menyesuaikan jarak lintasan kapal feri sesuai referensi pelayaran setempat, perbarui angka `distance_km` dan field `distance_source` pada dua ruas tersebut di `data/toba_route_graph.json` (lalu jalankan ulang `uv run --locked pytest -q -ra tests/test_route_graph.py`).
2. **Pengambilan Tangkapan Layar Resmi & Rekaman Video Presentasi (W13):**
   * Jalankan `uv run --locked python app.py`, ikuti 5 adegan demo di Bagian 1 untuk mengambil tangkapan layar resolusi penuh (mode Terang/Gelap, Peta Folium + perbandingan A\* vs UCS, Kartu Konfirmasi HITL, Tab Statistik, dan Panel Observability) serta merekam video demonstrasi/persiapan presentasi di depan dosen.
3. **Penyusunan & Pemeriksaan Akhir Laporan PDF Milestone 5:**
   * Salin angka metrik uji offline, uji online (`analysis/m5_online_eval_report.md`), dan tangkapan layar ke dokumen laporan Bab V kelompok Anda, periksa kelengkapan identitas anggota kelompok, lalu ekspor ke format PDF final sesuai ketentuan pengumpulan mata kuliah.
4. **Verifikasi Ketersediaan Kuota `.env` Sebelum Demo Langsung:**
   * Sesaat sebelum sesi presentasi dimulai, pastikan `GEMINI_API_KEY` di `.env` aktif dan tidak sedang terkena limit RPM/RPD. Jika mendadak terjadi gangguan jaringan atau limit kuota di ruang kelas, segera alihkan sidebar ke mode **RAG-Only (Offline)** yang sudah teruji penuh.
