<div align="center">

# 🌊 Toba Copilot
### **Enterprise AI Assistant & Decision Support System untuk Kawasan Pariwisata Danau Toba**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Astral uv](https://img.shields.io/badge/uv-Package%20Manager-DE5FE9?style=for-the-badge&logo=astral&logoColor=white)](https://docs.astral.sh/uv/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-HNSW%20Cosine-FF6F00?style=for-the-badge)](https://www.trychroma.com/)
[![Model](https://img.shields.io/badge/SBERT-Multilingual%20MiniLM%20L12-00897B?style=for-the-badge)](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)
[![FastMCP](https://img.shields.io/badge/FastMCP-stdio%20JSON--RPC-1E88E5?style=for-the-badge)](https://gofastmcp.com/)
[![Tests](https://img.shields.io/badge/Pytest-Offline%20%2B%20Online-2EA44F?style=for-the-badge&logo=pytest&logoColor=white)](#pengujian-dan-reproduksi)
[![License: MIT](https://img.shields.io/badge/License-MIT-F7DF1E?style=for-the-badge)](LICENSE)

*Dikembangkan untuk Mata Kuliah **10S3001 Kecerdasan Buatan (+P)** — Program Studi Sistem Informasi, **Institut Teknologi Del***

[**🏛️ Latar Belakang**](#latar-belakang) •
[**🧭 Arsitektur**](#arsitektur-sistem) •
[**📂 Struktur Repositori**](#struktur-repositori) •
[**🧠 Formulasi M1–M4**](#formulasi-milestone) •
[**🔬 Eksplorasi Ilmiah**](#eksplorasi-ilmiah) •
[**🚀 Instalasi**](#instalasi-dan-quick-start) •
[**🤖 Cara Pakai AI**](#cara-menggunakan-ai)

</div>

---

> ### 📊 Status & Linimasa Pengerjaan Proyek
>
> 🟢 **Milestone 1 (W02)** &nbsp;`[SELESAI]`&nbsp; : Problem Framing, PEAS, & Baseline Route Search (UCS & A*)  
> 🟢 **Milestone 2 (W04)** &nbsp;`[SELESAI]`&nbsp; : Business Constraint Optimization Problem (CSP / GAC + MRV)  
> 🟢 **Milestone 3 (W07)** &nbsp;`[SELESAI]`&nbsp; : Knowledge Base Korpus & ChromaDB Persistent Vector Search (3.308 chunk, 12 dokumen + 404 record)  
> 🟢 **Milestone 4 (W11)** &nbsp;`[SELESAI]`&nbsp; : Agentic RAG Pipeline (`chat.py`, `agent_core.py`, FastMCP `stdio`, SQLite operasional, Guardrails, Golden Set 11/12 lulus; S06 terbuka)  
> 🟢 **Milestone 5 (W13)** &nbsp;`[SELESAI]`&nbsp; : Interactive Web Application, Peta Folium, HITL & Analytics Dashboard (`app.py`, Gradio `6.27.0`)
>
> *Antarmuka utama saat ini adalah **web Gradio**: `uv run --locked python app.py`, tersedia di `http://127.0.0.1:7860` secara bawaan. Atur `TOBA_WEB_PORT` untuk memilih port lain. CLI `chat.py` tetap tersedia sebagai antarmuka alternatif.*

### Hasil Uji Akses Gemini untuk Milestone 4

Pada 9 Desember 2026 (`2026-12-09T08:42:04Z`), tim menguji konektivitas SDK Python `google-genai` (`2.24.0`) melalui skrip [`analysis/smoke_test_gemini.py`](analysis/smoke_test_gemini.py) menggunakan `GEMINI_API_KEY` (lihat hasil terstruktur pada [`analysis/gemini_smoke_test.json`](analysis/gemini_smoke_test.json) dan templat konfigurasi [`.env.example`](.env.example)):

* **`gemini-2.5-flash`** *(model tertulis di modul T04)*: API key proyek sempat melihat ID ini di daftar model, tetapi panggilan `generate_content` mengembalikan **`404 NOT_FOUND`** (`279.11 ms`) dengan pesan bahwa `models/gemini-2.5-flash` sudah tidak tersedia bagi pengguna baru dan menyarankan **`models/gemini-3.5-flash-lite`**. Pada proyek ini tidak ada pengalihan model otomatis.
* **`gemini-3.5-flash-lite`** *(model pengganti terkonfigurasi di `.env`)*: panggilan `generate_content` berhasil dengan respons **`"SIAP"`** (`402.88 ms`), `model_version` yang dilaporkan server API adalah **`gemini-3.5-flash-lite`**, dan penggunaan token tercatat `27` input + `2` output = `29` total token.

---

## 👥 Tim Pengembang — Kelompok 7

| NIM | Nama Mahasiswa | Peran & Fokus Tanggung Jawab |
|:---:|---|---|
| **12S24003** | **Michael Pratama Nasution** | 🧠 **AI Architect & Model Lead** — *Arsitektur Vektor, Seleksi Model, Formulasi Matematis, Orkestrasi ReAct & Evaluasi Golden Set* |
| **12S24027** | **Grasia Simanullang** | ⚙️ **Integration & Interface Engineer** — *Pipeline Ingestion ChromaDB, Semantic Retriever, FastMCP Server/Client, CLI, Guardrail & Unit Testing* |
| **12S24042** | **Ventyola Rohati Napitupulu** | 📚 **Data & Knowledge Engineer** — *Kurasi Korpus Regulasi/SOP, IDP Cleaning, Sanitasi PII, SQLite Snapshot & Recursive Chunking* |

---

<a id="latar-belakang"></a>
## 🏛️ Latar Belakang Singkat

Dinas Kebudayaan dan Pariwisata Kabupaten Toba menghadapi tantangan berupa **fragmentasi informasi regulasi & destinasi**, keterbatasan sistem pencarian berbasis kata kunci kaku (*lexical mismatch*), serta ketimpangan eksposur terhadap **UMKM lokal**.

**Toba Copilot** hadir menjembatani kebutuhan personalisasi wisatawan dan kepatuhan regulasi daerah melalui integrasi empat pilar kecerdasan buatan:
1. **Optimasi Rute Graf (UCS & A\*)** untuk efisiensi jarak antar-destinasi (M1).
2. **Penyelesaian Batasan Bisnis (CSP / COP)** untuk merangkai paket wisata paling ekonomis sesuai anggaran dan kuota wajib UMKM (M2).
3. **Memori Semantik Korpus (ChromaDB Vector Search)** untuk temu balik informasi regulasi, standar CHSE/pondok wisata, dan fakta destinasi dalam Bahasa Indonesia secara akurat (M3).
4. **Orkestrasi Agentic RAG & FastMCP (`stdio`)** untuk memadukan penalaran LLM Gemini dengan alat bisnis lokal, audit sitasi bukti, dan pagar pengaman masukan/keluaran (M4).

---

## 🎯 Kemampuan dan Batas Cakupan

| Kebutuhan | Kemampuan Saat Ini | Batasan |
|---|---|---|
| Tarif, jam buka, alamat, dan detail destinasi | Membaca snapshot dataset lokal SQLite (`404` record) | Bukan harga/status real-time; data kosong (`NULL`) berarti belum diketahui |
| Regulasi, retribusi, CHSE, standar pondok wisata, dan rencana pariwisata | Menelusuri `12` dokumen `D01`–`D12` di ChromaDB dengan ID bukti | Tahun dan isi sumber harus diperiksa; Perda 2012 bukan bukti tarif hari ini |
| Katalog hotel, restoran, dan destinasi | Memfilter record SQLite melalui MCP (`cari_katalog_wisata`) | Cakupan kabupaten dan atribut belum merata |
| Paket sesuai anggaran dan UMKM | Solver memilih satu item dari masing-masing `4` kategori | Belum otomatis memperhitungkan transportasi, jumlah orang, atau jumlah malam |
| Rute kunjungan | UCS/A* menghitung jarak minimum pada graf contoh | Hanya `7` simpul; belum mencakup lalu lintas, jadwal feri, atau waktu tempuh aktual |

Simpul graf M1 saat ini: `Ambarita`, `Balige`, `Bukit_Pahoda`, `Desa_Ulos_Meat`, `Muara`, `Parapat`, dan `Tomok`. **Anggaran paket memakai rupiah; batas rute memakai kilometer.** Paket dan rute dihitung terpisah; lokasi hasil paket belum otomatis dipetakan ke simpul graf.

Belum tersedia reservasi, pembayaran, stok kamar, jadwal kapal real-time, atau tarif resmi seluruh tempat wisata. Label UMKM adalah **indikasi berbasis dataset**, bukan verifikasi legal. `Gratis`/Rp0 dibedakan dari harga `NULL` yang tidak diketahui. Harga minimum paket merupakan estimasi snapshot, bukan jaminan biaya maksimum.

---

<a id="arsitektur-sistem"></a>
## 🧭 Arsitektur Sistem

### Arsitektur End-to-End (M1 – M5)

```mermaid
flowchart TD
    U(["👤 Wisatawan / Pemangku Kebijakan"]) -->|"Kueri Bahasa Alami & Preferensi"| WEB["🌐 Antarmuka Web Gradio (app.py — M5)"]
    WEB --> AG["🤖 Agentic AI Orchestrator<br/>(agent_core.py: Gemini ReAct + RAG + MCP)"]
    CLI["💻 CLI Alternatif (chat.py)"] --> AG

    subgraph CoreAI ["⚙️ Core Intelligence & Knowledge Engines (M1 – M3)"]
        direction LR
        KB[("🗄️ Enterprise Knowledge Base<br/>ChromaDB HNSW Cosine — M3")]
        DB[("🗃️ Operational Snapshot<br/>SQLite Read-Only — M4")]
        RS["🗺️ Route Optimizer<br/>UCS & A* Search (search.py) — M1"]
        CS["🧩 Package Constraint Solver<br/>GAC + MRV Backtracking (solver.py) — M2"]
    end

    AG -->|"1. Semantic Retrieval + Metadata Filter"| KB
    AG <-->|"2. FastMCP JSON-RPC via stdio (mcp_server.py)"| DB
    AG <-->|"3. Optimasi Rute & Jarak"| RS
    AG <-->|"4. Optimasi Paket & Anggaran"| CS

    AG -->|"Jawaban + Sitasi Terverifikasi + Thought Trace"| WEB
    AG -->|"Jawaban teks"| CLI
```

### Detail Orkestrasi Agen & FastMCP (Milestone 4)

```mermaid
flowchart TD
    User[Pengguna] --> Web[Gradio - antarmuka utama]
    Web --> Agent[agent_core.py - agen ReAct]
    CLI[chat.py - CLI alternatif] --> Agent
    Agent <--> Gemini[Gemini API - function calling]
    Agent --> RAG[cari_dokumen_pengetahuan]
    RAG --> Chroma[(ChromaDB - M3)]
    Agent --> Client[src/mcp_client.py]
    Client <-->|JSON-RPC melalui stdio| MCP[mcp_server.py - FastMCP]
    MCP --> SQLite[(SQLite snapshot - read only)]
    MCP --> CSP[solver.py - CSP/COP M2]
    MCP --> Route[search.py - UCS dan A* M1]
    Agent --> Audit[Audit sitasi dan sanitasi output]
    Audit --> Web
    Audit --> CLI
```

Gemini memilih alat melalui *function calling*; aplikasi mengelola loop ReAct secara eksplisit (`MAX_RAG_CALLS_PER_RUN = 2`, deteksi aksi duplikat, batas putaran `TOBA_AGENT_MAX_STEPS`, serta retry terbatas untuk galat sementara Gemini `429`/`503`). Hal ini tidak menjamin semua pertanyaan selesai dalam lima putaran.

| Alat | Jenis | Sumber / Perhitungan |
|---|---|---|
| `cari_dokumen_pengetahuan` | Alat lokal agen | Pencarian semantik ChromaDB (`toba_knowledge_base`); bukan alat server MCP |
| `cek_detail_lokasi` | Alat FastMCP | Detail record SQLite berdasarkan nama atau ID |
| `cari_katalog_wisata` | Alat FastMCP | Pencarian dan filter katalog SQLite (`kategori`, `kabupaten`, `harga`, dll.) |
| `optimasi_paket_wisata` | Alat FastMCP | Kandidat SQLite → Solver CSP/COP (`solver.py` dengan GAC, MRV, branch-and-bound) |
| `hitung_rute_optimal` | Alat FastMCP | Graf M1 → Pencarian rute optimal UCS/A* (`search.py`) dengan batas jarak km |

SQLite diakses dengan `mode=ro` dan parameter kueri terikat. *Allowlist* alat, pembungkus observasi, deteksi pola masukan berbahaya, sanitasi output, dan registri bukti berada di [`src/guardrails.py`](src/guardrails.py), [`src/citation_guard.py`](src/citation_guard.py), dan [`src/mcp_client.py`](src/mcp_client.py).

---

<a id="struktur-repositori"></a>
## 📂 Struktur Repositori

Repositori disusun secara modular berdasarkan progres setiap milestone pengembangan:

### **Milestone 1 — Baseline Route Search (UCS & A\*)**

```text
Enterprise-AI-Copilot/
├── search.py                      # Baseline search Uniform Cost Search (UCS) & A*
└── test_search.py                 # Unit test search (admissibility & optimalitas A*)
```

### **Milestone 2 — Business Constraint Solver (CSP / COP)**

```text
Enterprise-AI-Copilot/
├── solver.py                      # CSP / COP constraint solver (GAC + Backtracking MRV)
├── test_solver.py                 # Unit test solver (edge cases & budget limit)
├── analysis/
│   ├── sensitivity_analysis.py    # Analisis sensitivitas solver CSP (reproducible, seed 42)
│   ├── sensitivity_scale.csv      # Hasil eksperimen skala domain CSP
│   ├── sensitivity_budget.csv     # Hasil eksperimen ketatnya anggaran CSP
│   ├── scale_space_vs_nodes.png   # Grafik ruang pencarian vs node
│   └── scale_time.png             # Grafik waktu eksekusi
└── docs/
    └── milestone2_formal_model.md # Formalisasi matematis COP (X, D, C)
```

### **Milestone 3 — Enterprise Knowledge Base & Vector Semantic Search**

```text
Enterprise-AI-Copilot/
├── corpus/
│   ├── manifest.csv               # Katalog metadata 12 dokumen regulasi resmi (D01–D12)
│   ├── check_pdf.py               # Utilitas validasi kualitas PDF
│   ├── extract_pages.py           # Ekstraksi rentang halaman relevan
│   └── raw/                       # Berkas PDF sumber asli
├── data/
│   ├── corpus/                    # Korpus teks bersih 12 dokumen + dataset pariwisata
│   │   ├── D01_perda_tobasa_12_2012_retribusi_rekreasi.txt
│   │   ├── ... (12 berkas teks regulasi/SOP resmi)
│   │   ├── cleaning_report.csv    # Laporan audit pembersihan teks regulasi
│   │   ├── hackathon_tourism_clean.jsonl         # 404 record fakta destinasi bersih
│   │   └── hackathon_tourism_cleaning_report.csv # Laporan pembersihan dataset
│   ├── chunks/                    # Potongan teks hasil word-aware chunking
│   │   ├── chunks.jsonl           # 3.308 chunk terstruktur siap indeks
│   │   ├── chunking_experiment.csv# Eksperimen grid parameter chunking
│   │   ├── chunk_stats.csv        # Statistik panjang token per sumber
│   │   └── token_distribution.png # Visualisasi kurva distribusi token
│   └── chroma_db/                 # Basis data vektor persisten ChromaDB (dibangun lokal; diabaikan Git)
├── src/
│   ├── preprocess.py              # Rule-based text cleaner dokumen PDF
│   ├── preprocess_tourism_dataset.py # Pembersih dataset fakta pariwisata
│   ├── chunking.py                # Word-aware recursive chunker & tokenizer
│   ├── ingest.py                  # Pipeline batch embedding & indexing ChromaDB
│   ├── retriever.py               # Semantic search engine, metadata filter & guardrail
│   └── check_db.py                # Skrip inspeksi & verifikasi isi database vektor
├── tests/
│   ├── test_chunking.py           # Unit test chunking & preservasi makna
│   ├── test_preprocess.py         # Unit test pembersihan teks regulasi
│   ├── test_preprocess_tourism_dataset.py # Unit test sanitasi dataset pariwisata
│   ├── test_ingest.py             # Unit test persistensi basis data vektor & HNSW
│   └── test_retrieval.py          # Unit test temu balik semantik & guardrail
├── analysis/
│   ├── benchmark.py               # Benchmark temu balik semantik 5 kueri bisnis & metrik IR
│   ├── retrieval_benchmark_rerun.csv # Rekapitulasi hasil evaluasi temu balik semantik
│   ├── threshold_rerun.csv        # Kalibrasi ambang guardrail 14 kueri (tau = 0.58)
│   ├── verify_index.py            # Verifikasi penuh ID, jumlah, dimensi & metadata indeks
│   ├── comparative_lexical.py     # Komparasi TF-IDF vs dense semantic search
│   ├── lexical_vs_dense.csv       # Bukti empiris kelemahan TF-IDF pada kueri sinonim/parafrasa
│   ├── model_comparison.py        # Komparasi model Multilingual vs English-Only
│   ├── multilingual_vs_english.csv# Bukti margin pemisahan 7.3x lebih tajam pada model Multilingual
│   ├── latency_benchmark.py       # Benchmark latensi pencarian HNSW ANN vs Linear Brute-Force
│   └── latency_benchmark.csv      # Hasil recall 100% dan proyeksi komputasi skala enterprise
└── docs/
    └── milestone3_plan.md         # Panduan, pembagian peran & roadmap eksekusi M3
```

### **Milestone 4 — Agentic RAG Pipeline, FastMCP & Evaluasi Golden Set**

```text
Enterprise-AI-Copilot/
├── chat.py                        # CLI alternatif & single-shot (--trace, --rag-only, --once)
├── agent_core.py                  # Orkestrator ReAct Gemini, routing alat, budget RAG & loop guard
├── mcp_server.py                  # Server FastMCP (stdio JSON-RPC) dengan 4 alat bisnis
├── data/
│   └── toba_operational.db        # SQLite operasional 404 record (dibangun lokal; diabaikan Git)
├── src/
│   ├── build_operational_db.py    # Builder atomik JSONL bersih -> SQLite operasional
│   ├── mcp_client.py              # Klien MCP stdio persisten, allowlist & timeout
│   ├── guardrails.py              # Deteksi prompt-injection/OOD, pembungkus observasi & sanitasi output
│   ├── citation_guard.py          # Registri bukti & audit sitasi [Dxx-cyyy], [R-...], [MCP:...]
│   └── telemetry.py               # Pelacakan span eksekusi, durasi & konsumsi token
├── analysis/
│   ├── smoke_test_gemini.py       # Uji konektivitas Gemini API & pencatatan model aktual
│   ├── gemini_smoke_test.json     # Hasil smoke test Gemini (9 Desember 2026)
│   ├── capture_mcp_jsonrpc.py     # Perekam handshake & frame JSON-RPC server MCP
│   ├── mcp_jsonrpc_trace.jsonl    # Rekaman frame JSON-RPC (15 frame)
│   ├── mcp_jsonrpc_trace.txt      # Ringkasan trace protokol MCP
│   ├── evaluate_agent.py          # Runner evaluasi 12 skenario Golden Set (S01–S12)
│   ├── agent_eval_summary.csv     # Ringkasan metrik evaluasi per skenario
│   ├── agent_transcripts.jsonl    # Transkrip lengkap trace & observasi evaluasi
│   └── agent_transcripts_report.md# Laporan evaluasi Golden Set M4
├── tests/
│   ├── test_operational_db.py     # Unit test builder SQLite & rebuild atomik
│   ├── test_mcp_server.py         # Unit test 4 alat FastMCP & kontrak harga NULL
│   ├── test_guardrails.py         # Unit test guardrails & audit sitasi
│   ├── test_agent_core.py         # Unit test loop ReAct, retry & klien MCP
│   ├── test_cli.py                # Unit test argumen CLI, mode --rag-only & prasyarat
│   └── test_evaluate_agent.py     # Unit test offline evaluator Golden Set
├── data-needs/
│   └── laporan_kebutuhan_data.md  # Laporan celah data & rencana riset pengayaan tim
└── docs/
    └── milestone4_plan.md         # Rencana implementasi bertahap Milestone 4
```

### **Milestone 5 — Antarmuka Web Interaktif, Peta Folium, HITL & Evaluasi Online**

```text
Enterprise-AI-Copilot/
├── app.py                         # Dashboard web Gradio 6.27.0 (sidebar, 2 kolom, streaming, HITL, peta & statistik)
├── data/
│   └── toba_route_graph.json      # Graf 18 simpul dan 50 ruas berarah (46 jalan OSRM + 4 estimasi feri)
├── src/
│   ├── build_route_graph.py       # Pembangun graf dari koordinat SQLite, jarak dan geometri OSRM
│   ├── route_graph.py             # Loader graf M5 (extended/m1_baseline) + pembanding A* vs UCS
│   ├── mcp_service.py             # Pembungkus FastMCP aman-konkurensi (asyncio.Lock, auto-reconnect) & health check
│   ├── map_viz.py                 # Peta interaktif Folium OpenStreetMap (iframe srcdoc), badge OSRM/estimasi & Google Maps URL
│   ├── stats_viz.py               # Grafik Matplotlib sebaran 404 record SQLite & efisiensi A* vs UCS
│   └── ui_helpers.py              # Sanitasi XSS/path/API key, formatter <details>, Thought Trace, Sitasi & 10 metrik Observability
├── analysis/
│   ├── evaluate_m5_online.py      # Runner smoke test Gemini + 9 skenario integrasi end-to-end M5 (Online)
│   ├── m5_gemini_smoke_test.json  # Bukti smoke test koneksi Gemini API M5
│   ├── m5_online_eval.json        # Hasil terstruktur & telemetri 9 skenario online M5
│   ├── m5_online_eval_summary.csv # Ringkasan CSV evaluasi online M5
│   └── m5_online_eval_report.md   # Laporan ringkas Markdown evaluasi online M5
├── tests/
│   ├── test_route_graph.py        # Unit test graf rute 18 simpul, Bukit Pahoda (Balige) & Bukit Holbung
│   ├── test_app.py                # Unit & integrasi offline UI/HITL/isolasi 2 sesi gradio_client (Tier 1–3)
│   └── test_m5_online.py          # Rangkaian uji @pytest.mark.online (terpisah dari pytest default)
├── data-needs/
│   └── panduan_demo_dan_laporan_m5.md # Naskah live demo <=3 menit, outline Bab V & checklist manual tim
└── docs/
    └── milestone5_plan.md         # Cetak biru arsitektur, UX Toba Editorial & QA Milestone 5
```

### **Fondasi Proyek & Konfigurasi**

```text
Enterprise-AI-Copilot/
├── src/                           # Modul aplikasi, retrieval, visualisasi, dan MCP
├── .env.example                   # Templat variabel lingkungan tanpa kunci
├── .python-version                # Target versi Python reproduksi (3.11)
├── pyproject.toml / uv.lock       # Konfigurasi & lockfile dependensi (Astral uv)
├── LICENSE                        # Lisensi proyek (MIT)
└── README.md                      # Dokumentasi komprehensif sistem
```

---

<a id="formulasi-milestone"></a>
## 🧠 Ringkasan Teknis & Formulasi per Milestone

### Formulasi Ruang Keadaan (Milestone 1)

Masalah rute itinerary dimodelkan sebagai graf berbobot $G=(V,E)$, dengan state $x=(n, V_{\text{visited}})$, aksi berpindah antar-simpul bertetangga dalam batas anggaran jarak, dan *goal state* tercapai saat seluruh destinasi target telah dikunjungi dengan total biaya minimum.

* **Uniform Cost Search (UCS)** — Optimal, mengekspansi simpul berdasarkan biaya kumulatif riil `g(n)` murni.
* **A\* Search** — Mengekspansi berdasarkan `f(n) = g(n) + h(n)` dengan heuristik jarak geodesik Haversine yang diskalakan menggunakan faktor $\rho = \min(\text{bobot\_edge} / \text{haversine\_edge})$ sehingga terbukti **admissible** dan **consistent** (teruji otomatis di [`test_search.py`](test_search.py)).

> [!NOTE]
> Batas jarak diperlakukan sebagai kendala kelayakan transisi pada `g(n)`, sehingga representasi *state* tetap ringkas pada pasangan `(node, visited)`.

---

### Formulasi CSP / COP (Milestone 2)

Pemilihan kombinasi paket wisata (*akomodasi*, *restoran*, *destinasi utama*, dan *destinasi UMKM*) diformulasikan sebagai *Constraint Optimization Problem* (COP) $\langle X, D, C \rangle$ untuk meminimalkan fungsi objektif biaya total dengan menjamin keterlibatan UMKM lokal:
* **Generalized Arc Consistency (GAC)** — Memangkas (*domain pruning*) kandidat yang secara absolut melanggar batasan anggaran maupun syarat wajib UMKM sebelum pohon pencarian dibangun.
* **Backtracking + Heuristik MRV & Branch-and-Bound** — Memilih variabel dengan domain tersisa terkecil (*Minimum Remaining Values*) serta memangkas cabang sub-optimal secara dinamis.

---

### Basis Pengetahuan Korpus & Vector Semantic Search (Milestone 3)

Pada Milestone 3 dibangun memori semantik perusahaan (*Enterprise Knowledge Base*) menggunakan **ChromaDB persisten** dengan indeks graf **HNSW (Cosine Similarity)** dan model **SBERT `paraphrase-multilingual-MiniLM-L12-v2`** (384 dimensi):
* **Korpus Regulasi & SOP Resmi**: 12 dokumen hukum/regulasi kepariwisataan kawasan Danau Toba (`D01`–`D12`, `2.799` chunk) + 404 record dataset fakta destinasi dan fasilitas (`509` chunk), total **3.308 chunk** terindeks.
* **Word-Aware Recursive Chunker**: Memotong teks berdasarkan hierarki batas paragraf, kalimat, dan kata dengan *sliding window overlap* tanpa memenggal kata atau menghilangkan kata negasi hukum.
* **Semantic Retriever & Out-of-Domain Guardrail**: Mendukung *metadata filtering* (`kategori`, `source_type`, `doc_id`) dan ambang batas empiris terkalibrasi ($\tau = 0.58$) untuk menolak kueri di luar domain pariwisata Toba.
* **Evaluasi IR Komprehensif**: Diukur menggunakan metrik **Precision@k**, **Recall@k**, **MRR** (*Mean Reciprocal Rank*), dan **nDCG@k** (*normalized Discounted Cumulative Gain*).

<details>
<summary>📊 <b>Klik untuk melihat Tabel Hasil Benchmark 5 Kueri Bisnis (Milestone 3)</b></summary>
<br/>

| ID | Skenario Kueri Uji Bisnis | Top-1 Similarity | Status Guardrail ($\tau=0.58$) | $P@3$ | $R@3$ lokal | $\text{MRR}$ | $\text{nDCG@3}$ |
|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Q1** | *Exact Match* — `tarif retribusi tempat rekreasi dan sarana olah raga` | `0.7548` | ✅ Lolos (In-Domain) | `1.00` | `0.60` | `1.00` | `1.00` |
| **Q2** | *Parafrasa/Sinonim* — `berapa biaya tiket masuk tempat wisata pantai dan pesisir danau toba` | `0.6756` | ✅ Lolos (In-Domain) | `1.00` | `0.60` | `1.00` | `1.00` |
| **Q3** | *Metadata Filter (`standar_layanan`)* — `kamar tidur dan fasilitas toilet tamu` | `0.7454` | ✅ Lolos (In-Domain) | `1.00` | `0.60` | `1.00` | `1.00` |
| **Q4** | *Kueri Ambigu* — `keamanan dan kenyamanan tempat menginap` | `0.6377` | ✅ Lolos (In-Domain) | `1.00` | `0.60` | `1.00` | `1.00` |
| **Q5** | *Out-of-Domain* — `rumus kalkulus turunan dan integral fungsi trigonometri aljabar` | `0.3845` | 🛡️ **Ditolak Guardrail** | `1.00`* | `1.00`* | `1.00`* | `1.00`* |

*\*`R@3 lokal = 0.60` (3/5 kandidat teratas, bukan recall seluruh korpus; mengacu pada [`analysis/retrieval_benchmark_rerun.csv`](analysis/retrieval_benchmark_rerun.csv) dan Laporan M3 hlm. 18–19). Pada Q5, nilai `1.00` merupakan indikator penolakan guardrail yang berhasil. Pada kalibrasi 14 kueri ([`analysis/threshold_rerun.csv`](analysis/threshold_rerun.csv)), ambang `0.58` menerima 7/10 kueri bisnis dan menolak 4/4 kueri luar domain.*

</details>

---

### Agentic RAG Pipeline & FastMCP (Milestone 4)

Pada Milestone 4, seluruh mesin M1–M3 dihubungkan dalam satu agen ReAct berbasis `google-genai` (*function calling*):
* **SQLite Snapshot Read-Only (`data/toba_operational.db`)**: Dibangun secara atomik dari JSONL bersih (`404` record) dan diakses server MCP dengan `mode=ro`.
* **FastMCP `stdio` (`mcp_server.py`)**: Mengekspos 4 alat bisnis (`cek_detail_lokasi`, `cari_katalog_wisata`, `optimasi_paket_wisata`, `hitung_rute_optimal`) dengan kontrak ketat perbedaan harga `NULL` vs `Rp0`.
* **Audit Sitasi & Guardrails**: Setiap klaim sumber wajib merujuk ID bukti yang terekam pada `EvidenceRegistry` (`[Dxx-cyyy]`, `[R-...]`, `[MCP:nama_alat | ID]`); tag sitasi tanpa bukti nyata akan dihapus dan diberi peringatan.
* **Telemetri & Golden Set**: Setiap eksekusi merekam `trace_id`, span (`llm_call`, `rag_retrieval`, `mcp_tool_call`), latensi, dan token, lalu dievaluasi pada 12 skenario Golden Set (`S01`–`S12`).

### Antarmuka Web Interaktif Gradio & Pengayaan Sistem (Milestone 5)

Pada Milestone 5, seluruh mesin M1–M4 disajikan ke dalam antarmuka web **Gradio `6.27.0`** (`app.py`) dengan identitas visual *Toba Lake & Ulos Editorial*:
* **Hybrid Streaming & Transparansi**: Event aktivitas agen/alat dan *Thought Trace* mengalir real-time melalui `TobaReActAgent.astream_events()`, sementara teks jawaban akhir hanya dialirkan per potongan setelah melewati `verify_and_clean_citations()` dan `sanitize_output()` (dengan dukungan blok `<details>` opsional). Panel kanan selalu menampilkan **Thought Trace**, **Sitasi Terverifikasi (aman-XSS)**, dan **10 metrik Observability aktual**.
* **Dua Mode Operasional & Dual HITL**: Sidebar menyediakan peralihan antara **Full Agent (Online)** (default, Gemini + FastMCP + RAG nyata) dan **RAG-Only (Offline)** (ChromaDB M3 lokal tanpa kuota Gemini), serta kendali HITL terpadu (**Mode Otomatis** dan **Mode Konfirmasi** yang menjeda eksekusi `optimasi_paket_wisata` / `hitung_rute_optimal` untuk ubah parameter, **Setujui & Jalankan**, atau **Batal** per sesi `gr.State`).
* **Graf Rute Diperluas 18 Simpul & Visualisasi Peta Folium (`src/route_graph.py`, `src/map_viz.py`)**: Menjaga baseline M1 7 simpul (`search.py`) tetap utuh sementara memperluas jaringan wisata menjadi 18 simpul (termasuk **Bukit Holbung** serta koreksi koordinat **Bukit Pahoda** ke Balige) dengan **23 pasang ruas jalan OSRM** dan **2 pasang ruas estimasi feri**, lengkap dengan perbandingan langsung **A\* vs UCS**, statistik 404 record SQLite, serta tombol eksternal **Buka di Google Maps**.

---

<a id="eksplorasi-ilmiah"></a>
## 🔬 Eksplorasi Akademik Lanjutan (Materi Perkuliahan W06 & W07)

Sebagai pengayaan materi perkuliahan **Minggu 06 (Intelligent Document Processing / OCR)** dan **Minggu 07 (NLP Evolution, Vector Embeddings & Vector Store)**, proyek ini menyertakan empat pembuktian empiris:

<details open>
<summary><b>1. Komparasi Penelusuran Leksikal (TF-IDF) vs Dense Semantic Search</b> (<code>analysis/comparative_lexical.py</code>)</summary>
<br/>

Menguji secara langsung keterbatasan model leksikal (*Bag-of-Words*) terhadap fenomena *vocabulary mismatch*:
* Pada kueri harfiah (*exact keyword*), baik TF-IDF (`0.6120`) maupun Dense Vector (`0.7548`) berhasil menemukan dokumen Perda Retribusi.
* Namun pada **kueri parafrasa/sinonim**, skor TF-IDF jatuh ke **`0.1590`** (gagal mengenali sinonim *"tempat menginap warga"* $\leftrightarrow$ *"pondok wisata"*), sedangkan **Dense Semantic Retrieval** tetap stabil di **`0.6756`**.

</details>

<details>
<summary><b>2. Validasi Model Multilingual vs Monolingual English — Slide W07 Hal. 26</b> (<code>analysis/model_comparison.py</code>)</summary>
<br/>

Membuktikan secara matematis mengapa teks Bahasa Indonesia wajib menggunakan model embedding multibahasa:

| Metrik Evaluasi | `paraphrase-multilingual-MiniLM-L12-v2` | `all-MiniLM-L6-v2` (English-Only) |
|---|:---:|:---:|
| Rata-rata Skor Kueri **In-Domain** | `0.6243` | `0.5623` |
| Rata-rata Skor Kueri **Out-of-Domain (OOD)** | `0.2490` | `0.5107` |
| **Separability Margin ($\Delta$)** | **`+0.3753`** | **`+0.0517`** |

> [!IMPORTANT]
> Model **Multilingual** memberikan margin pemisahan kelas **7.3x lipat lebih tajam** (`+0.3753` vs `+0.0517`), sehingga ambang batas *guardrail* `0.58` dapat memisahkan kueri sah dan kueri luar domain tanpa tumpang tindih (*zero false-positive*).

</details>

<details>
<summary><b>3. Benchmark Latensi & Skalabilitas Memori: HNSW ANN vs Brute-Force Scan</b> (<code>analysis/latency_benchmark.py</code>)</summary>
<br/>

Mengukur *pure search time*, akurasi *recall*, dan proyeksi kompleksitas $\mathcal{O}(\log N)$ graf HNSW berbanding $\mathcal{O}(N \cdot d)$ *exact linear scan* pada korpus vektor 384 dimensi (`float32`):

| Skala Korpus ($N$ Dokumen) | Linear Brute-Force $\mathcal{O}(N \cdot d)$ | ChromaDB HNSW $\mathcal{O}(\log N)$ | Recall@5 HNSW | Estimasi RAM Index |
|---|:---:|:---:|:---:|:---:|
| **$N = 3.308$ (Korpus Aktual)** | `0.35 ms` | `3.29 ms` | **100.00%** | `~8.48 MB` |
| **$N = 10.000$** *(Proyeksi)* | `1.06 ms` | `3.74 ms` | ~99–100% | `~25.6 MB` |
| **$N = 100.000$** *(Proyeksi)* | `10.62 ms` | `4.67 ms` | ~98–99% | `~256.3 MB` |
| **$N = 1.000.000$** *(Skala Enterprise)* | **`106.21 ms`** | **`5.61 ms`** | ~95–98% | `~2.56 GB` |

</details>

<details>
<summary><b>4. Prinsip Intelligent Document Processing (IDP) & Redaksi PII — Materi W06</b> (<code>src/preprocess*.py</code>)</summary>
<br/>

* **Sanitasi Artefak OCR & Layout**: Menghapus *watermark* berulang katalog BPS, menyambung kata terpenggal tanda hubung (*hyphenation*), dan membersihkan *running headers/footers* tanpa merusak judul Pasal regulasi.
* **Preservasi Kata Negasi Hukum**: Memastikan kata krusial seperti `tidak`, `bukan`, `dilarang`, dan `tanpa` tidak pernah terhapus oleh *stopword removal* agar arti pasal hukum tidak terbalik.
* **Perlindungan Privasi (PII Redaction)**: Menghapus identitas pengulas serta menyamarkan nomor telepon dan alamat surel pada dataset ulasan pariwisata sebelum masuk ke basis data vektor publik.

</details>

---

<a id="instalasi-dan-quick-start"></a>
<a id="instalasi--menjalankan-astral-uv"></a>
## 🚀 Instalasi & Quick Start (Astral uv)

### 1. Siapkan perangkat dan dependensi

Diperlukan Git, [**Astral uv**](https://docs.astral.sh/uv/getting-started/installation/), internet untuk pemasangan pertama, dan ruang disk untuk dependensi Python/PyTorch serta model embedding. GPU tidak wajib. Proyek menyatakan Python `>=3.11`; [`.python-version`](.python-version) memilih **3.11** untuk reproduksi. Gunakan [lockfile](uv.lock) agar versi dependensi konsisten.

```console
git clone https://github.com/MichaelNasution/Enterprise-AI-Copilot.git
cd Enterprise-AI-Copilot
uv sync --locked
```

Jalankan perintah berikutnya dari **root repositori**, tempat `chat.py` dan `pyproject.toml` berada. `uv` membuat dan memakai `.venv` otomatis; tidak perlu aktivasi manual. Jika Python 3.11 belum tersedia, jalankan `uv python install 3.11`, lalu ulangi `uv sync --locked`.

### 2. Konfigurasikan Gemini (`.env`)

Untuk pengguna baru, salin templat berikut. Jika `.env` sudah ada, periksa isinya tanpa menimpa kunci yang telah disimpan.

```powershell
# PowerShell
Copy-Item .env.example .env
notepad .env
```

```bash
# Bash / macOS / Linux
cp .env.example .env
```

Isi kunci dari [Google AI Studio](https://aistudio.google.com/apikey):

```dotenv
GEMINI_API_KEY=isi_kunci_Anda_di_sini
GEMINI_MODEL=gemini-3.5-flash-lite
TOBA_CHROMA_DIR=./data/chroma_db
TOBA_OPERATIONAL_DB=./data/toba_operational.db
TOBA_RAG_THRESHOLD=0.58
TOBA_AGENT_MAX_STEPS=5
TOBA_MCP_TIMEOUT_SEC=15
```

`.env` diabaikan Git. **Jangan pernah commit `.env` atau API key**; jangan pula memasukkan kunci ke README, tangkapan layar, atau transkrip publik. Jika `GOOGLE_API_KEY` juga disetel, **kunci itu didahulukan**. Environment proses yang sudah disetel mengalahkan nilai dalam `.env`.

Tanpa API key, Anda tetap dapat menjalankan mode **`--rag-only`** setelah indeks dibangun. Mode AI penuh mengirim pertanyaan, riwayat yang dipakai, dan observasi alat/kutipan sumber ke Gemini API; gunakan data yang boleh diproses layanan tersebut.

### 3. Bangun kedua database lokal

Database tidak disertakan dalam Git. Sumber bersih dan chunk sudah tersedia, sehingga setup normal tidak memerlukan dataset mentah atau ekstraksi ulang PDF.

```console
uv run --locked python -m src.build_operational_db
uv run --locked python -m src.ingest
```

* Builder membuat `data/toba_operational.db` dari [JSONL wisata bersih](data/corpus/hackathon_tourism_clean.jsonl), dengan target **404 record**. Database lama diganti secara atomik setelah validasi berhasil.
* Ingestion membuat `data/chroma_db` dari [chunks.jsonl](data/chunks/chunks.jsonl), dengan target **3.308 chunk**, koleksi `toba_knowledge_base`, embedding **384 dimensi**, dan metrik **cosine**.
* Ingestion pertama mengunduh `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` dari Hugging Face. Embedding dapat memakan beberapa menit pada CPU. Tunggu sampai selesai.

Kedua perintah builder/ingestion di atas memakai **path default** dan tidak membaca path dari `.env`. Lihat bagian [Konfigurasi](#konfigurasi) untuk path khusus.

### 4. Periksa setup, modul M1–M3, dan jalankan antarmuka utama

```console
# Verifikasi database vektor & uji RAG tanpa API key
uv run --locked python -m src.check_db
uv run --locked python chat.py --rag-only --once "tarif retribusi tempat rekreasi dan sarana olah raga"

# Antarmuka utama: web Gradio (port bawaan 7860)
uv run --locked python app.py

# Opsional: pilih port web lain (PowerShell), lalu jalankan app.py
$env:TOBA_WEB_PORT = "7861"
uv run --locked python app.py

# Opsional: chat agen AI penuh di terminal (CLI menjalankan server MCP otomatis)
uv run --locked python chat.py

# Opsional: jalankan modul standalone M1, M2, dan eksperimen akademik M3
uv run --locked python search.py
uv run --locked python solver.py
uv run --locked python -m analysis.sensitivity_analysis
uv run --locked python -m analysis.benchmark
uv run --locked python -m analysis.comparative_lexical
uv run --locked python -m analysis.model_comparison
uv run --locked python -m analysis.latency_benchmark
```

---

<a id="cara-menggunakan-ai"></a>
## 🤖 CLI Alternatif (`chat.py`)

Antarmuka utama adalah aplikasi web Gradio melalui `uv run --locked python app.py`. Bagian ini menjelaskan CLI alternatif untuk penggunaan terminal dan pengujian tertentu.

### Percakapan interaktif

```console
uv run --locked python chat.py
```

Setelah muncul `Tanya Toba Copilot >`, ketik pertanyaan dan tekan Enter. CLI meluncurkan server FastMCP secara otomatis di latar belakang; tidak perlu membuka terminal kedua.

Contoh sesi:

```text
Tanya Toba Copilot > Berapa kisaran harga tiket masuk dan jam operasional Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?
Tanya Toba Copilot > Kalau Bukit Pahoda, apakah gratis dan jam berapa bukanya menurut dataset?
Tanya Toba Copilot > /trace
Tanya Toba Copilot > /reset
Tanya Toba Copilot > exit
```

| Perintah Sesi | Fungsi |
|---|---|
| `/trace` | Mengaktifkan/menyembunyikan tampilan *Thought Trace* |
| `/reset` | Menghapus riwayat percakapan sesi ini |
| `q`, `quit`, `exit` | Menutup sesi dan koneksi MCP dengan bersih |
| `Ctrl+C` atau EOF | Keluar dari input interaktif |

Sesi menyimpan paling banyak **6 pasangan tanya-jawab terakhir** berstatus `COMPLETED` atau `CLARIFICATION_NEEDED` di memori selama sesi berjalan. Gunakan `/reset` ketika berpindah topik. Jika agen meminta klarifikasi untuk pertanyaan ambigu (mis. *"berapa ongkos masuknya?"*), berikan nama destinasi yang dimaksud.

### Dua pertanyaan demo setelah instalasi

**Demo 1 — Fakta destinasi dari SQLite (`cek_detail_lokasi`):**

```console
uv run --locked python chat.py --once "Berapa kisaran harga tiket masuk dan jam operasional Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?"
```

Periksa bahwa jejak memanggil `cek_detail_lokasi`, jawaban menyebut **Rp5.000–Rp10.000**, jam **07.00–21.30**, dan catatan snapshot. Sitasi acuan: `[MCP:cek_detail_lokasi | 9730123eaff5fd42d751]`. Redaksi kalimat dapat berbeda antar-eksekusi.

**Demo 2 — Regulasi dan fakta destinasi (`cari_dokumen_pengetahuan` + `cek_detail_lokasi`):**

```console
uv run --locked python chat.py --once "Apa objek retribusi menurut Perda 12/2012, dan berapa kisaran tiket masuk Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset? Apakah data tersebut membuktikan pantai itu dipungut retribusi Pemda hari ini?"
```

Periksa bahwa agen memakai `cari_dokumen_pengetahuan` dan `cek_detail_lokasi`, menyertakan sitasi kedua sumber, serta tidak menyimpulkan pungutan Pemda hari ini hanya dari Perda 2012 dan snapshot harga. Isi regulasi yang diharapkan: pelayanan rekreasi, pariwisata, dan olahraga yang disediakan, dimiliki, dan/atau dikelola Pemda.

### Contoh pertanyaan lain

* **Regulasi:** *"Apa objek Retribusi Tempat Rekreasi dan Olahraga menurut Pasal 4 ayat (1) Perda Nomor 12 Tahun 2012?"*
* **Katalog:** *"Carikan penginapan di Kabupaten Toba yang memiliki data harga dalam dataset."*
* **Paket:** *"Susunkan paket wisata di Kabupaten Toba dengan anggaran Rp350.000 yang wajib menyertakan UMKM. Jelaskan basis harga dan biaya yang belum tercakup."*
* **Rute:** *"Hitung rute optimal dari Balige mengunjungi Muara dan Parapat dengan batas 150 km."*
* **Standar layanan:** *"Apa standar kebersihan toilet fasilitas publik menurut panduan CHSE hotel?"*

Sebutkan nama tempat, kabupaten, batas biaya/jarak, serta sumber/tahun jika relevan. Solver paket memilih **akomodasi, restoran, destinasi utama, dan destinasi UMKM** dari kandidat yang tersedia. Hasil `infeasible` dapat berarti kategori/harga belum tersedia dalam dataset; bukan bukti bahwa usaha itu tidak ada di dunia nyata.

### Pencarian tanpa Gemini (`--rag-only`)

```console
uv run --locked python chat.py --rag-only
uv run --locked python chat.py --rag-only --once "kamar tidur dan fasilitas toilet tamu"
```

Mode ini menampilkan maksimal 3 hasil beserta cuplikan dan skor kemiripan, **bukan jawaban sintesis LLM**. Tidak memakai API Gemini, MCP, atau SQLite. Diperlukan ChromaDB dan model embedding lokal; setelah model tersimpan di cache, mode ini dapat digunakan tanpa internet. `/trace` dan `/reset` hanya berlaku pada mode agen penuh.

### Pilihan CLI

```console
uv run --locked python chat.py --help
uv run --locked python chat.py --no-trace
uv run --locked python chat.py --model gemini-3.5-flash-lite --max-steps 5 --once "Apakah masuk ke Bukit Pahoda gratis menurut dataset?"
```

| Opsi | Perilaku |
|---|---|
| `--once "pertanyaan"` | Menjawab sekali lalu keluar; tidak ada konteks antarproses |
| `--trace` / `--no-trace` | Jejak aktif secara default; menyembunyikannya hanya mengubah tampilan |
| `--rag-only` | Pencarian M3 tanpa LLM dan MCP |
| `--model NAMA` | Mengalahkan `GEMINI_MODEL` |
| `--max-steps N` | Batas putaran agen; bilangan bulat positif, default `5` |
| `--db PATH` | Berkas SQLite operasional, bukan direktori ChromaDB |

### Membaca jawaban dan status

Setiap respons agen terdiri atas 4 bagian:
1. **Jawaban:** hasil sintesis atau penjelasan mengapa pertanyaan belum dapat dijawab.
2. **Sitasi Terverifikasi:** ID bukti yang diperoleh pada permintaan ini. `[D01-c044]` menunjuk chunk dokumen; `[R-...]` menunjuk chunk dataset; `[MCP:nama_alat | ID]` menunjuk observasi alat.
3. **Thought Trace:** ringkasan alasan aksi, alat, argumen, observasi, dan durasi. Ini jejak eksekusi aplikasi, bukan penalaran internal lengkap model.
4. **Ringkasan Eksekusi:** status, model diminta/aktual, trace ID, latensi, dan token.

**Sitasi valid membuktikan ID sumber tersedia, bukan bahwa setiap klaim didukung isi sumber.** Selalu baca kutipan, tahun, dan catatan snapshot. Audit sitasi dapat menghapus sitasi tidak terverifikasi dan menampilkan peringatan.

| Status | Arti / Tindakan |
|---|---|
| `COMPLETED` | Agen menghasilkan jawaban; tetap periksa sumber dan batasannya |
| `CLARIFICATION_NEEDED` | Lengkapi nama lokasi atau informasi yang diminta |
| `REFUSED_GUARDRAIL` | Masukan diblokir; ajukan pertanyaan wisata sesuai cakupan |
| `MODEL_ERROR` | Periksa kunci, model, jaringan, dan kuota Gemini |
| `MAX_STEPS_EXCEEDED` | Batas putaran tercapai; pecah atau perjelas pertanyaan |
| `DUPLICATE_ACTION_ABORTED` | Aksi berulang dihentikan; perjelas pertanyaan/sumber |

---

## 🌐 Antarmuka Web Interaktif (`app.py`)

Jalankan purwarupa web Gradio secara lokal (mendukung isolasi sesi independen via `gr.State`):

```console
uv run --locked python app.py
```

Buka [http://127.0.0.1:7860](http://127.0.0.1:7860). Jika Toba Copilot sudah aktif, perintah yang sama akan menampilkan alamat server yang sedang berjalan. Untuk memuat perubahan kode, tekan `Ctrl+C` di terminal yang menjalankan server lalu jalankan kembali perintah di atas.

Jika sebelumnya Anda mengatur port lain di PowerShell, jalankan `Remove-Item Env:TOBA_WEB_PORT -ErrorAction SilentlyContinue` untuk kembali ke port bawaan. Jika port 7860 dipakai aplikasi lain, kosongkan port tersebut terlebih dahulu. Toba Copilot tidak berpindah port secara otomatis.

* **Sidebar Kontrol & Status:** Beralih antara **Full Agent (Online)** dan **RAG-Only (Offline)**, pilih **Mode Otomatis** atau **Mode Konfirmasi (HITL)** sebelum eksekusi solver/rute, atur algoritma (**A\*** / **UCS**), topologi graf (**18 Simpul** / **Baseline M1 7 Simpul**), `MAX_STEPS`, penyematan `<details>`, serta pantau status nyata Gemini, ChromaDB (`3.308 chunk`), FastMCP (`4 alat`), dan **10 metrik Observability aktual** per sesi.
* **Tab Peta Rute & Lokasi (P1 + P2):** Menampilkan peta interaktif **Folium + OpenStreetMap**, jalur jalan OSRM sesuai arah perjalanan, jarak estimasi feri, kartu perbandingan A\* vs UCS, dan tombol **Buka di Google Maps**.
  * Pada graf diperluas, peta menggambar jalan dari data [OSRM](https://router.project-osrm.org/) dan [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) yang disimpan lokal. Garis berakhir pada titik akses kendaraan sehingga dapat sedikit berbeda dari pin destinasi. Peta tidak menggambar garis pada ruas tanpa data lintasan, termasuk penyeberangan feri dan graf simulasi M1.
  * Aplikasi tidak memanggil OSRM saat pengguna bertanya. Untuk memperbarui graf, jalankan `uv run --locked python -m src.build_route_graph` dengan internet lalu mulai ulang aplikasi. Pembangun memeriksa jarak serta lintasan setiap arah sebelum mengganti graf lama. Kondisi lalu lintas dan jadwal feri tidak tersedia.
* **Tab Statistik & Performa (P1):** Memvisualisasikan sebaran 404 record SQLite (148 indikasi UMKM, 82 tiket gratis Rp0, 322 terpetakan koordinat) dan grafik perbandingan ekspansi simpul serta waktu komputasi lokal A\* vs UCS.
* **Panel Jejak & Sitasi:** `gr.Accordion` di bawah tab kanan agar *Thought Trace* dan *Sitasi Terverifikasi* tetap mudah diaudit sepanjang sesi.

Untuk otomasi, jangan hanya mengandalkan exit code: CLI `--once` mengembalikan `1` untuk `MODEL_ERROR` atau prasyarat gagal, tetapi penolakan/cutoff dapat keluar dengan `0`. Penolakan domain atau klarifikasi juga dapat muncul dalam jawaban berstatus `COMPLETED`.

---

<a id="konfigurasi"></a>
## ⚙️ Konfigurasi & MCP Mandiri

| Variabel | Default | Kegunaan |
|---|---|---|
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Kosong | Kredensial; `GOOGLE_API_KEY` diprioritaskan |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model agen/evaluasi live |
| `TOBA_WEB_PORT` | `7860` | Port antarmuka web Gradio |
| `TOBA_CHROMA_DIR` | `./data/chroma_db` | Direktori indeks retriever |
| `TOBA_OPERATIONAL_DB` | `./data/toba_operational.db` | SQLite CLI/MCP |
| `TOBA_RAG_THRESHOLD` | `0.58` | Ambang cosine per chunk; perubahan perlu evaluasi ulang |
| `TOBA_AGENT_MAX_STEPS` | `5` | Batas putaran agen |
| `TOBA_MCP_TIMEOUT_SEC` | `15` | Timeout per panggilan MCP, bukan durasi maksimum seluruh jawaban |

CLI dan evaluator memuat `.env`; ingestion, builder, dan server MCP mandiri tidak memuatnya otomatis. Prioritas DB CLI: `--db` → environment/`.env` → default. Flag `--model` dan `--max-steps` juga didahulukan atas `.env`. Evaluator memiliki `--db` sendiri dengan default DB proyek.

Untuk path khusus, bangun lewat API Python lalu sesuaikan `TOBA_CHROMA_DIR` dan `TOBA_OPERATIONAL_DB` di `.env`:

```console
uv run --locked python -c "from pathlib import Path; from src.build_operational_db import build_operational_db; print(build_operational_db(db_path=Path('scratch/custom/toba.db')))"
uv run --locked python -c "from src.ingest import run_ingestion; run_ingestion(db_path='scratch/custom/chroma_db')"
uv run --locked python chat.py --db scratch/custom/toba.db
```

### MCP mandiri dan rekaman protokol

Untuk klien MCP eksternal yang mendukung `stdio`:

```console
uv run --locked python mcp_server.py
```

Server menunggu pesan JSON-RPC; ini **bukan chat terminal atau server HTTP**. Konfigurasikan command `uv`, args `["run", "--locked", "python", "mcp_server.py"]`, dan working directory root repo pada klien eksternal. Jika klien tidak mendukung working directory, gunakan `["--directory", "PATH_ABSOLUT_REPO", "run", "--locked", "python", "mcp_server.py"]`. DB khusus diberikan melalui `TOBA_OPERATIONAL_DB`. Server mandiri tidak membutuhkan Gemini API.

Rekam handshake, daftar alat, pemanggilan sukses, dan penanganan error:

```console
uv run --locked python -m analysis.capture_mcp_jsonrpc
```

Perintah ini meluncurkan server sendiri dan memperbarui [`analysis/mcp_jsonrpc_trace.jsonl`](analysis/mcp_jsonrpc_trace.jsonl) serta [`analysis/mcp_jsonrpc_trace.txt`](analysis/mcp_jsonrpc_trace.txt). Jalankan pada salinan terpisah bila tidak ingin menimpa bukti yang telah di-commit.

---

<a id="evaluasi-golden-set"></a>
## 📊 Evaluasi Golden Set (Milestone 4)

Evaluasi memakai Gemini API sungguhan dan mengonsumsi kuota API. Gunakan direktori keluaran terpisah agar bukti Fase 6 tetap tersimpan:

```console
uv run --locked python -m analysis.evaluate_agent --scenarios S02 S04 --output-dir scratch/eval-demo
uv run --locked python -m analysis.evaluate_agent --delay-seconds 8 --output-dir scratch/eval-m4
```

Tanpa `--scenarios`, runner menjalankan `S01`–`S12`. Opsi lain: `--model NAMA`, `--db PATH`, dan `--help`. Default keluaran adalah `analysis/`. Setiap run menghasilkan `agent_transcripts.jsonl`, `agent_eval_summary.csv`, dan `agent_transcripts_report.md`. Exit code `0` berarti runner selesai; **periksa `verdict`/`checks`**, karena belum tentu semua skenario `PASS`.

Bukti Fase 6 tanggal **9 Desember 2026**, model `gemini-3.5-flash-lite`:
* **Skor Lulus Keseluruhan**: **11/12 skenario lulus (91,7%)**
* **Tool Routing Accuracy**: **100,0%**
* **Mean Citation Precision**: **1,0000**
* **Mean Faithfulness Score**: **0,9444**
* **Self-Correction S10 (`ToolError` → Perbaikan Mandiri)**: **TERBUKTI**
* **Integritas SQLite `places` Pasca-S12 (`mode=ro`)**: **404 baris** utuh

*(Catatan: S11 memakai kegagalan sumber terkontrol, dan penilaian faithfulness memakai pemeriksaan khusus skenario, bukan audit manusia atas setiap klaim bebas.)*

> [!WARNING]
> **Keterbatasan Terbuka — S06 masih gagal:** pertanyaan tarif resmi seluruh pantai tahun 2029 menurut Perpres 89/2024 memperoleh `top_similarity = 0.5777`, tepat di bawah ambang `0.58`. Bukti proyeksi kunjungan/pendapatan (`D03-c144`) tidak kembali, sehingga sebagian penjelasan umum model tidak didukung observasi (`Faithfulness 1/3`). Model tidak mengarang angka tiket, tetapi belum memenuhi pemeriksaan grounding. Masalah ini tidak dianggap selesai hanya karena sitasi lain valid.

Lihat [`analysis/agent_eval_summary.csv`](analysis/agent_eval_summary.csv), [`analysis/agent_transcripts.jsonl`](analysis/agent_transcripts.jsonl), dan [`analysis/agent_transcripts_report.md`](analysis/agent_transcripts_report.md). Uji konektivitas terpisah: `uv run --locked python -m analysis.smoke_test_gemini` memanggil API dan memperbarui [`analysis/gemini_smoke_test.json`](analysis/gemini_smoke_test.json).

---

<a id="pengujian-dan-reproduksi"></a>
## 🧪 Pengujian dan Reproduksi

Setelah kedua database dibangun, jalankan suite pengujian offline dari root repositori:

```console
uv run --locked pytest -q
```

Suite pengujian default mengecualikan tes bertanda `online` (`addopts = "-m 'not online'"`) dan tidak mengonsumsi kuota Gemini API. Tes online terpisah memakai Gemini API sungguhan dan dapat mengonsumsi kuota.

Untuk menjalankan pengujian integrasi **online** terpisah menggunakan Gemini API, FastMCP `stdio`, ChromaDB, dan SQLite asli (menghasilkan `analysis/m5_gemini_smoke_test.json` dan `analysis/m5_online_eval.*` tanpa menimpa artefak M4):

```console
uv run --locked pytest -m online -v -s
```

Untuk mencegah akses Hugging Face setelah model tersimpan di cache:

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --locked pytest -q -ra
# Hapus pengaturan saat perlu mengunduh model lagi:
Remove-Item Env:HF_HUB_OFFLINE, Env:TRANSFORMERS_OFFLINE -ErrorAction SilentlyContinue
```

Padanan Bash: `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --locked pytest -q -ra`. Ini hanya mengatur akses Hugging Face; mode agen tetap membutuhkan Gemini API.

Pemeriksaan integritas indeks lengkap:

```console
uv run --locked python -m analysis.verify_index
```

Perintah ini memeriksa kesesuaian ID, jumlah, dimensi, dan metadata, serta **menulis ulang** [`analysis/threshold_rerun.csv`](analysis/threshold_rerun.csv). Snapshot berisi `2.799` chunk dokumen dan `509` chunk dataset dari `12` dokumen serta `404` record sumber.

Untuk reproduksi bersih, clone ke folder lain, ikuti instalasi, buat `.venv` dan kedua database dari sumber Git, jalankan tes, lalu coba **dua demo** di atas. Verifikasi silang oleh anggota tim lain pada mesin berbeda tetap diperlukan untuk membuktikan panduan dapat diikuti mandiri tanpa cache lokal.

### Ringkasan Verifikasi Fase 7 — 9 Desember 2026

Panduan diuji pada Windows dengan Python **3.11.16** dan uv **0.13.8**, menggunakan snapshot file Git dari commit `6c184d1` pada direktori terpisah (virtual environment, SQLite, dan ChromaDB dibuat baru; cache paket/model pada mesin yang sama masih digunakan):
* `uv sync --locked` berhasil memasang dependensi di environment baru.
* SQLite berisi **404 record**; verifikasi indeks memastikan **3.308 ID chunk**, **384 dimensi**, metrik **cosine**, dan **12 dokumen**.
* `uv run --locked pytest -q -ra`: **114 passed in 24.99s**.
* Mode `--rag-only` mengembalikan 3 chunk `D01` untuk contoh retribusi, top similarity **0.7548**.
* Rekaman MCP menghasilkan **15 frame JSON-RPC** dan empat alat bisnis terdaftar.
* Kedua demo README selesai dengan `COMPLETED`, model diminta/aktual `gemini-3.5-flash-lite`, dan nol span error.
* Perintah interaktif `/trace`, `/reset`, dan `exit` berhasil dijalankan.

---

<a id="pemecahan-masalah"></a>
## 🛠️ Pemecahan Masalah

| Gejala | Pemeriksaan / Tindakan |
|---|---|
| `uv` tidak dikenali | Pasang `uv` dari dokumentasi resminya, lalu buka terminal baru |
| Python / dependensi tidak cocok | Gunakan Python 3.11 dan `uv sync --locked` |
| Key tidak ditemukan / `401` / `403` | Isi `.env`; periksa `GOOGLE_API_KEY` yang mungkin mengalahkan `GEMINI_API_KEY`, akses akun, dan kuota |
| `404 NOT_FOUND` Gemini | Periksa ID model untuk akun; atur `GEMINI_MODEL` atau `--model` |
| `429` / `503` Gemini | Retry terbatas aktif; tunggu kuota/layanan pulih atau tambah `--delay-seconds` pada evaluasi |
| SQLite tidak ditemukan | Jalankan `uv run --locked python -m src.build_operational_db`; `--db` harus berkas SQLite, bukan folder |
| Koleksi tidak ada / indeks kosong | Selesaikan `uv run --locked python -m src.ingest`; cocokkan `TOBA_CHROMA_DIR` |
| Model embedding gagal dimuat | Izinkan unduhan pertama; jangan aktifkan mode offline sebelum cache tersedia |
| Pesan `Could not reach the Hub` saat offline | Jika dilanjutkan `Using cached commit hash` dan model berhasil dimuat, cache lokal sedang dipakai (bukan kegagalan chat) |
| MCP timeout / terputus | Periksa path DB dan stderr; jalankan `tests/test_mcp_server.py`; sesuaikan `TOBA_MCP_TIMEOUT_SEC` bila perlu |
| Pertanyaan wisata tidak terjawab | Sebutkan tempat/topik lebih spesifik; data dapat belum tersedia atau retrieval di bawah ambang `0.58` |
| Paket `infeasible` | Periksa anggaran, wilayah, harga, dan 4 kategori kandidat; jangan mengganti harga `NULL` dengan nol |
| Karakter rusak saat redirect | Gunakan UTF-8; pada PowerShell setel `$env:PYTHONIOENCODING = 'utf-8'` |

---

## 📚 Pengayaan Data & Pengembangan Lanjutan

* **Kebutuhan Riset Data Tim**: Lihat [`data-needs/laporan_kebutuhan_data.md`](data-needs/laporan_kebutuhan_data.md). Celah mencakup cakupan 3 kabupaten KSPN (`Karo`, `Dairi`, `Pakpak Bharat`), harga/jam buka, fasilitas, transportasi, label halal, regulasi terbaru pasca UU HKPD, provenance URL, dan FAQ bahasa sehari-hari (termasuk untuk menutup celah S06).
* **Aturan Pembaruan Data**: Fakta baru masuk ke **korpus RAG, SQLite, atau graf** sesuai jenisnya. Sesudah data berubah, tinjau sumber, tanggal, izin, dan metadata; bangun ulang artefak terkait dan evaluasi ulang. Builder dan tes saat ini mengunci jumlah baseline (`404` record / `3.308` chunk), sehingga penambahan record memerlukan pembaruan kontrak jumlah serta fixture.
* **Catatan Upsert ChromaDB**: Ingestion menggunakan *upsert*: chunk yang dihapus dari sumber tidak otomatis hilang dari indeks lama. Bangun indeks di direktori baru lalu verifikasi sebelum mengarahkannya ke CLI.
* **Privasi & Sumber Mentah**: Dataset mentah berisi data pribadi tidak disertakan; pemakaian normal memakai data bersih. Pra-pemrosesan ulang dapat membutuhkan sumber mentah yang tidak ada pada clone publik.
* **Laporan PDF**: Dokumen laporan Milestone 4 disusun oleh tim dan akan diperiksa kelengkapannya setelah tersedia.

---

<div align="center">

📄 Dirilis di bawah lisensi [**MIT License**](LICENSE) • **Kelompok 7 — 10S3001 Kecerdasan Buatan, Institut Teknologi Del (2026)**

</div>
