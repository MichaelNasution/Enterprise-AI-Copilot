# Toba Copilot

Enterprise AI Assistant untuk informasi dan perencanaan wisata Danau Toba. Pengguna bertanya dalam Bahasa Indonesia melalui terminal; agen Gemini memilih pencarian dokumen, mengambil fakta destinasi dari SQLite, atau menjalankan solver paket dan rute melalui FastMCP.

Proyek mata kuliah **10S3001 Kecerdasan Buatan (+P), Sistem Informasi, Institut Teknologi Del — Kelompok 7**.

**Status:** implementasi M1–M4 dan evaluasi Golden Set tersedia. Antarmuka yang dapat digunakan saat ini adalah **CLI `chat.py`**. Web/Gradio merupakan rencana M5. Pengayaan data dan penyusunan laporan PDF M4 dikerjakan tim; evaluasi M4 masih memiliki satu skenario gagal (S06).

## Daftar isi

- [Kemampuan dan batas cakupan](#kemampuan-dan-batas-cakupan)
- [Instalasi dari clone baru](#instalasi-dari-clone-baru)
- [Cara menggunakan AI](#cara-menggunakan-ai)
- [Konfigurasi](#konfigurasi)
- [Arsitektur dan alat](#arsitektur-dan-alat)
- [Pengujian dan reproduksi](#pengujian-dan-reproduksi)
- [Evaluasi Golden Set](#evaluasi-golden-set)
- [Pemecahan masalah](#pemecahan-masalah)
- [Data dan pengembang](#data-dan-pengembang)

## Kemampuan dan batas cakupan

| Kebutuhan | Kemampuan saat ini | Batasan |
|---|---|---|
| Tarif, jam buka, alamat, dan detail destinasi | Membaca snapshot dataset lokal | Bukan harga/status real-time; data kosong berarti belum diketahui |
| Regulasi, retribusi, CHSE, standar pondok wisata, dan rencana pariwisata | Menelusuri 12 dokumen D01–D12 dengan ID bukti | Tahun dan isi sumber harus diperiksa; Perda 2012 bukan bukti tarif hari ini |
| Katalog hotel, restoran, dan destinasi | Memfilter record SQLite melalui MCP | Cakupan kabupaten dan atribut belum merata |
| Paket sesuai anggaran dan UMKM | Solver memilih satu item dari masing-masing 4 kategori | Belum otomatis memperhitungkan transportasi, jumlah orang, atau jumlah malam |
| Rute kunjungan | UCS/A* menghitung jarak minimum pada graf contoh | Hanya 7 simpul; belum mencakup lalu lintas, jadwal feri, atau waktu tempuh aktual |

Simpul graf: `Ambarita`, `Balige`, `Bukit_Pahoda`, `Desa_Ulos_Meat`, `Muara`, `Parapat`, dan `Tomok`. **Anggaran paket memakai rupiah; batas rute memakai kilometer.** Paket dan rute dihitung terpisah; lokasi hasil paket belum otomatis dipetakan ke simpul graf.

Belum tersedia reservasi, pembayaran, stok kamar, jadwal kapal real-time, atau tarif resmi seluruh tempat wisata. Label UMKM adalah **indikasi berbasis dataset**, bukan verifikasi legal. `Gratis`/Rp0 dibedakan dari harga `NULL` yang tidak diketahui. Harga minimum paket merupakan estimasi snapshot, bukan jaminan biaya maksimum.

## Instalasi dari clone baru

### 1. Siapkan perangkat dan dependensi

Diperlukan Git, [Astral uv](https://docs.astral.sh/uv/getting-started/installation/), internet untuk pemasangan pertama, dan ruang disk untuk dependensi Python/PyTorch serta model embedding. GPU tidak wajib. Proyek menyatakan Python `>=3.11`; [`.python-version`](.python-version) memilih **3.11** untuk reproduksi. Gunakan [lockfile](uv.lock) agar versi dependensi konsisten.

Perintah berikut berlaku di PowerShell maupun Bash:

```console
git clone --branch milestone-4 https://github.com/MichaelNasution/Enterprise-AI-Copilot.git
cd Enterprise-AI-Copilot
uv sync --locked
```

Jalankan perintah berikutnya dari **root repositori**, tempat `chat.py` dan `pyproject.toml` berada. `uv` membuat dan memakai `.venv` otomatis; tidak perlu aktivasi manual. Jika Python 3.11 belum tersedia, jalankan `uv python install 3.11`, lalu ulangi sinkronisasi.

### 2. Konfigurasikan Gemini

Untuk pengguna baru, salin templat berikut. Jika `.env` sudah ada, periksa isinya tanpa menimpa kunci yang telah disimpan.

PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

Bash/macOS/Linux:

```bash
cp .env.example .env
# Buka .env dengan editor Anda.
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

`.env` diabaikan Git. Jangan memasukkan kunci ke README, tangkapan layar, atau transkrip publik. Jika `GOOGLE_API_KEY` juga disetel, **kunci itu didahulukan**. Environment proses yang sudah disetel mengalahkan nilai dalam `.env`.

Modul T04 menyebut `gemini-2.5-flash`. Dalam [uji akses akun tim tanggal 9 Desember 2026](analysis/gemini_smoke_test.json), model tersebut mengembalikan `404 NOT_FOUND`, sedangkan `gemini-3.5-flash-lite` berhasil. Default proyek mengikuti hasil itu; ketersediaan model bergantung pada akun/API. Tidak ada pengalihan model otomatis. Periksa `Model Diminta` dan `Versi Aktual` pada setiap respons.

Tanpa API key, gunakan **`--rag-only`** setelah indeks dibangun. Mode AI penuh mengirim pertanyaan, riwayat yang dipakai, dan observasi alat/kutipan sumber ke Gemini API; gunakan data yang boleh diproses layanan tersebut.

### 3. Bangun kedua database lokal

Database tidak disertakan dalam Git. Sumber bersih dan chunk sudah tersedia, sehingga setup normal tidak memerlukan dataset mentah atau ekstraksi ulang PDF.

```console
uv run --locked python -m src.build_operational_db
uv run --locked python -m src.ingest
```

- Builder membuat `data/toba_operational.db` dari [JSONL wisata bersih](data/corpus/hackathon_tourism_clean.jsonl), dengan target **404 record**. Database lama diganti setelah validasi berhasil.
- Ingestion membuat `data/chroma_db` dari [chunks.jsonl](data/chunks/chunks.jsonl), dengan target **3.308 chunk**, koleksi `toba_knowledge_base`, embedding **384 dimensi**, dan metrik **cosine**.
- Ingestion pertama mengunduh `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` dari Hugging Face. Embedding dapat memakan beberapa menit pada CPU. Tunggu sampai selesai.

Kedua perintah builder/ingestion tersebut memakai **path default**, tidak membaca path dari `.env`. Gunakan path templat untuk setup pertama; lihat [Konfigurasi](#konfigurasi) untuk path khusus.

### 4. Periksa setup dan mulai chat

```console
uv run --locked python -m src.check_db
uv run --locked python chat.py --rag-only --once "tarif retribusi tempat rekreasi dan sarana olah raga"
uv run --locked python chat.py
```

Pencarian contoh seharusnya menampilkan chunk Perda D01 dan skor kemiripannya. Setelah muncul `Tanya Toba Copilot >`, ketik pertanyaan dan tekan Enter. CLI menjalankan server MCP otomatis; tidak perlu membuka server di terminal lain.

## Cara menggunakan AI

### Percakapan interaktif

```console
uv run --locked python chat.py
```

Contoh input:

```text
Tanya Toba Copilot > Berapa kisaran harga tiket masuk dan jam operasional Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?
Tanya Toba Copilot > Kalau Bukit Pahoda, apakah gratis dan jam berapa bukanya menurut dataset?
Tanya Toba Copilot > /trace
Tanya Toba Copilot > /reset
Tanya Toba Copilot > exit
```

| Perintah sesi | Fungsi |
|---|---|
| `/trace` | Mengaktifkan/menyembunyikan tampilan jejak aksi |
| `/reset` | Menghapus riwayat percakapan sesi ini |
| `q`, `quit`, `exit` | Menutup sesi dan koneksi MCP |
| `Ctrl+C` atau EOF | Keluar dari input interaktif |

Sesi menyimpan paling banyak **6 pasangan tanya-jawab terakhir** berstatus selesai atau membutuhkan klarifikasi. Riwayat hanya ada di memori selama sesi berjalan. Gunakan `/reset` ketika berpindah topik. Jika agen meminta klarifikasi untuk “berapa ongkos masuknya?”, berikan nama destinasi yang dimaksud.

### Dua pertanyaan demo setelah instalasi

**Demo 1 — fakta destinasi dari SQLite:**

```console
uv run --locked python chat.py --once "Berapa kisaran harga tiket masuk dan jam operasional Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?"
```

Periksa bahwa jejak memanggil `cek_detail_lokasi`, jawaban menyebut **Rp5.000–Rp10.000**, jam **07.00–21.30**, dan catatan snapshot. Sitasi acuan: `[MCP:cek_detail_lokasi | 9730123eaff5fd42d751]`. Redaksi bisa berbeda antar-eksekusi.

**Demo 2 — regulasi dan fakta destinasi:**

```console
uv run --locked python chat.py --once "Apa objek retribusi menurut Perda 12/2012, dan berapa kisaran tiket masuk Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset? Apakah data tersebut membuktikan pantai itu dipungut retribusi Pemda hari ini?"
```

Periksa bahwa agen memakai `cari_dokumen_pengetahuan` dan `cek_detail_lokasi`, menyertakan sitasi kedua sumber, serta tidak menyimpulkan pungutan Pemda hari ini hanya dari Perda 2012 dan snapshot harga. Isi regulasi yang diharapkan: pelayanan rekreasi, pariwisata, dan olahraga yang disediakan, dimiliki, dan/atau dikelola Pemda.

### Contoh pertanyaan lain

- **Regulasi:** “Apa objek Retribusi Tempat Rekreasi dan Olahraga menurut Pasal 4 ayat (1) Perda Nomor 12 Tahun 2012?”
- **Katalog:** “Carikan penginapan di Kabupaten Toba yang memiliki data harga dalam dataset.”
- **Paket:** “Susunkan paket wisata di Kabupaten Toba dengan anggaran Rp350.000 yang wajib menyertakan UMKM. Jelaskan basis harga dan biaya yang belum tercakup.”
- **Rute:** “Hitung rute optimal dari Balige mengunjungi Muara dan Parapat dengan batas 150 km.”
- **Standar layanan:** “Apa standar kebersihan toilet fasilitas publik menurut panduan CHSE hotel?”

Sebutkan nama tempat, kabupaten, batas biaya/jarak, serta sumber/tahun jika relevan. Solver paket memilih **akomodasi, restoran, destinasi utama, dan destinasi UMKM** dari kandidat yang tersedia. Hasil `infeasible` dapat berarti kategori/harga belum tersedia dalam dataset; bukan bukti bahwa usaha itu tidak ada di dunia nyata.

### Pencarian tanpa Gemini

```console
uv run --locked python chat.py --rag-only
uv run --locked python chat.py --rag-only --once "kamar tidur dan fasilitas toilet tamu"
```

Mode ini menampilkan maksimal 3 hasil beserta cuplikan dan skor, **bukan jawaban sintesis LLM**. Tidak memakai API Gemini, MCP, atau SQLite. Diperlukan ChromaDB dan model embedding lokal; setelah model tersimpan, dapat digunakan tanpa internet. `/trace` dan `/reset` hanya berlaku pada mode agen.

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
| `--max-steps N` | Batas putaran agen; gunakan bilangan bulat positif, default 5 |
| `--db PATH` | Berkas SQLite operasional, bukan direktori ChromaDB |

### Membaca jawaban dan status

1. **Jawaban:** hasil sintesis atau penjelasan mengapa pertanyaan belum dapat dijawab.
2. **Sitasi Terverifikasi:** ID bukti yang diperoleh pada permintaan ini. `[D01-c044]` menunjuk chunk dokumen; `[R-...]` menunjuk chunk dataset; `[MCP:nama_alat | ID]` menunjuk observasi alat.
3. **Thought Trace:** ringkasan alasan aksi, alat, argumen, observasi, dan durasi. Ini jejak eksekusi aplikasi, bukan penalaran internal lengkap model.
4. **Ringkasan Eksekusi:** status, model diminta/aktual, trace ID, latensi, dan token.

**Sitasi valid membuktikan ID sumber tersedia, bukan bahwa setiap klaim didukung isi sumber.** Baca kutipan, tahun, dan catatan snapshot. Audit dapat menghapus sitasi tidak terverifikasi dan menampilkan peringatan.

| Status | Arti/tindakan |
|---|---|
| `COMPLETED` | Agen menghasilkan jawaban; tetap periksa sumber dan batasannya |
| `CLARIFICATION_NEEDED` | Lengkapi nama lokasi atau informasi yang diminta |
| `REFUSED_GUARDRAIL` | Masukan diblokir; ajukan pertanyaan wisata sesuai cakupan |
| `MODEL_ERROR` | Periksa kunci, model, jaringan, dan kuota Gemini |
| `MAX_STEPS_EXCEEDED` | Batas putaran tercapai; pecah atau perjelas pertanyaan |
| `DUPLICATE_ACTION_ABORTED` | Aksi berulang dihentikan; perjelas pertanyaan/sumber |

Untuk otomasi, jangan hanya mengandalkan exit code: CLI `--once` mengembalikan 1 untuk `MODEL_ERROR` atau prasyarat gagal, tetapi penolakan/cutoff dapat keluar dengan 0. Penolakan domain atau klarifikasi juga dapat muncul dalam jawaban berstatus `COMPLETED`.

## Konfigurasi

| Variabel | Default | Kegunaan |
|---|---|---|
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Kosong | Kredensial; `GOOGLE_API_KEY` diprioritaskan |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model agen/evaluasi live |
| `TOBA_CHROMA_DIR` | `./data/chroma_db` | Direktori indeks retriever |
| `TOBA_OPERATIONAL_DB` | `./data/toba_operational.db` | SQLite CLI/MCP |
| `TOBA_RAG_THRESHOLD` | `0.58` | Ambang cosine per chunk; perubahan perlu evaluasi ulang |
| `TOBA_AGENT_MAX_STEPS` | `5` | Batas putaran agen |
| `TOBA_MCP_TIMEOUT_SEC` | `15` | Timeout MCP, bukan durasi maksimum seluruh jawaban |

CLI dan evaluator memuat `.env`; ingestion, builder, dan server MCP mandiri tidak memuatnya otomatis. Prioritas DB CLI: `--db` → environment/`.env` → default. Flag model/batas langkah juga didahulukan. Evaluator memiliki `--db` sendiri dengan default DB proyek; berikan flag itu jika memakai DB khusus.

Untuk path khusus, bangun lewat API Python, lalu sesuaikan `TOBA_CHROMA_DIR` dan `TOBA_OPERATIONAL_DB` dalam `.env`:

```console
uv run --locked python -c "from pathlib import Path; from src.build_operational_db import build_operational_db; print(build_operational_db(db_path=Path('scratch/custom/toba.db')))"
uv run --locked python -c "from src.ingest import run_ingestion; run_ingestion(db_path='scratch/custom/chroma_db')"
uv run --locked python chat.py --db scratch/custom/toba.db
```

## Arsitektur dan alat

```mermaid
flowchart TD
    User[Pengguna] --> CLI[chat.py - CLI]
    CLI --> Agent[agent_core.py - agen ReAct]
    Agent <--> Gemini[Gemini API - function calling]
    Agent --> RAG[cari_dokumen_pengetahuan]
    RAG --> Chroma[(ChromaDB - M3)]
    Agent --> Client[src/mcp_client.py]
    Client <-->|JSON-RPC melalui stdio| MCP[mcp_server.py - FastMCP]
    MCP --> SQLite[(SQLite snapshot - read only)]
    MCP --> CSP[solver.py - CSP/COP M2]
    MCP --> Route[search.py - UCS dan A* M1]
    Agent --> Audit[Audit sitasi dan sanitasi output]
    Audit --> CLI
```

Gemini memilih alat dengan function calling; aplikasi mengelola loop secara eksplisit. Ada maksimal 2 panggilan RAG per pertanyaan, deteksi aksi duplikat, batas putaran, serta retry terbatas untuk galat sementara Gemini seperti 429/503. Ini tidak menjamin semua pertanyaan selesai dalam lima putaran.

| Alat | Sumber/perhitungan |
|---|---|
| `cari_dokumen_pengetahuan` | Alat lokal agen untuk ChromaDB; bukan alat server MCP |
| `cek_detail_lokasi` | Detail record SQLite berdasarkan nama/ID |
| `cari_katalog_wisata` | Pencarian/filter katalog SQLite |
| `optimasi_paket_wisata` | Kandidat SQLite → CSP/COP dengan GAC, MRV, dan branch-and-bound |
| `hitung_rute_optimal` | Graf M1 → UCS/A* dengan batas jarak km |

SQLite diakses dengan `mode=ro` dan parameter kueri. Allowlist alat, pembungkus observasi, deteksi pola masukan berbahaya, sanitasi output, dan registri bukti berada di [guardrails](src/guardrails.py), [citation guard](src/citation_guard.py), dan [MCP client](src/mcp_client.py). Pengaman memiliki cakupan yang diuji, bukan jaminan bebas halusinasi.

### MCP mandiri dan rekaman protokol

Untuk klien MCP yang mendukung `stdio`:

```console
uv run --locked python mcp_server.py
```

Server menunggu pesan JSON-RPC; ini **bukan chat terminal atau server HTTP**. Konfigurasikan command `uv`, args `["run", "--locked", "python", "mcp_server.py"]`, dan working directory root repo pada klien eksternal. Jika klien tidak mendukung working directory, gunakan args `["--directory", "PATH_ABSOLUT_REPO", "run", "--locked", "python", "mcp_server.py"]`. DB khusus diberikan melalui environment `TOBA_OPERATIONAL_DB`. Server mandiri tidak membutuhkan Gemini API.

Rekam handshake, daftar alat, pemanggilan sukses, dan penanganan error yang disediakan proyek:

```console
uv run --locked python -m analysis.capture_mcp_jsonrpc
```

Perintah meluncurkan server sendiri dan memperbarui [trace JSONL](analysis/mcp_jsonrpc_trace.jsonl) serta [trace teks](analysis/mcp_jsonrpc_trace.txt). Jalankan di salinan reproduksi untuk mempertahankan bukti yang telah di-commit.

## Pengujian dan reproduksi

Setelah kedua database dibangun:

```console
uv run --locked pytest -q -ra
```

Suite Fase 6 mencatat **114 tes lulus**. Agen diuji dengan Gemini tiruan sehingga tidak menggunakan kuota API, tetapi sebagian tes memakai model embedding, ChromaDB persisten, dan MCP nyata dalam memori/subproses. Siapkan indeks dan cache model dahulu. Sejumlah tes mengunci baseline 404 record dan 3.308 chunk.

Untuk mencegah akses Hugging Face setelah model tersimpan:

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
uv run --locked pytest -q -ra
# Hapus pengaturan saat perlu mengunduh model lagi:
Remove-Item Env:HF_HUB_OFFLINE, Env:TRANSFORMERS_OFFLINE -ErrorAction SilentlyContinue
```

Padanan Bash: `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 uv run --locked pytest -q -ra`. Ini hanya mengatur akses Hugging Face; mode agen tetap membutuhkan Gemini API.

Pemeriksaan indeks lengkap:

```console
uv run --locked python -m analysis.verify_index
```

Perintah memeriksa kesesuaian ID, jumlah, dimensi, dan metadata, serta **menulis ulang** `analysis/threshold_rerun.csv`. Snapshot berisi 2.799 chunk dokumen dan 509 chunk dataset dari 12 dokumen serta 404 record sumber.

Untuk reproduksi bersih, clone ke folder lain, ikuti instalasi, buat `.venv` dan kedua database dari sumber Git, jalankan tes, lalu coba **dua demo** di atas. Catat commit (`git rev-parse HEAD`), versi Python/uv, hasil tes, model aktual, dan demo. Cache paket/model boleh dipakai tetapi perlu disebutkan; ini berbeda dari pemasangan pada mesin tanpa cache. Verifikasi silang oleh anggota tim lain tetap diperlukan untuk membuktikan panduan dapat diikuti mandiri.

### Verifikasi Fase 7 — 9 Desember 2026

Panduan diuji pada Windows dengan Python **3.11.16** dan uv **0.13.8**, menggunakan snapshot file Git dari commit `6c184d1` serta README yang diperbarui. Virtual environment, SQLite, dan ChromaDB dibuat baru di direktori terpisah; cache paket/model pada mesin yang sama masih digunakan. Ini bukan uji pada komputer anggota tim lain.

- `uv sync --locked` berhasil memasang dependensi di environment baru.
- SQLite berisi **404 record**; verifikasi indeks memastikan **3.308 ID chunk**, **384 dimensi**, metrik **cosine**, dan **12 dokumen**.
- `uv run --locked pytest -q -ra`: **114 passed in 24.99s**.
- Mode RAG-only mengembalikan 3 chunk D01 untuk contoh retribusi, top similarity **0.7548**.
- Rekaman MCP menghasilkan **15 frame JSON-RPC** dan empat alat bisnis terdaftar.
- Kedua demo README selesai dengan `COMPLETED`, model diminta/aktual `gemini-3.5-flash-lite`, dan nol span error. Demo 1 memanggil MCP; demo 2 memanggil RAG dan MCP dengan sitasi kedua sumber serta batasan snapshot.
- Perintah interaktif `/trace`, `/reset`, dan `exit` berhasil dijalankan.

Verifikasi ini tidak menjalankan ulang seluruh Golden Set atau menyelesaikan kegagalan S06; hasil Fase 6 di bawah tetap menjadi acuan evaluasi lengkap.

## Evaluasi Golden Set

Evaluasi memakai Gemini sungguhan dan mengonsumsi kuota API. Gunakan direktori keluaran terpisah agar bukti Fase 6 tetap tersimpan:

```console
uv run --locked python -m analysis.evaluate_agent --scenarios S02 S04 --output-dir scratch/eval-demo
uv run --locked python -m analysis.evaluate_agent --delay-seconds 8 --output-dir scratch/eval-m4
```

Tanpa `--scenarios`, runner menjalankan S01–S12. Opsi lain: `--model NAMA`, `--db PATH`, dan `--help`. Default keluaran adalah `analysis/`. Setiap run menghasilkan `agent_transcripts.jsonl`, `agent_eval_summary.csv`, dan `agent_transcripts_report.md`. Exit code 0 berarti runner selesai; **periksa verdict/checks**, karena belum tentu semua skenario PASS.

Bukti Fase 6 tanggal **9 Desember 2026**, model `gemini-3.5-flash-lite`: **11/12 skenario lulus**, routing alat 100%, mean citation precision 1,0000, dan mean faithfulness 0,9444. Ini hasil satu run pada Golden Set tetap, bukan jaminan akurasi semua pertanyaan. S11 memakai kegagalan sumber terkontrol. Penilaian faithfulness memakai pemeriksaan khusus skenario, bukan audit manusia atas setiap klaim bebas.

**S06 masih gagal:** pertanyaan tarif resmi seluruh pantai tahun 2029 menurut Perpres 89/2024 memperoleh top similarity sekitar `0.5777`, di bawah ambang `0.58`. Bukti proyeksi kunjungan/pendapatan tidak kembali dan sebagian penjelasan model tidak didukung observasi. Model tidak mengarang angka tiket, tetapi belum memenuhi pemeriksaan grounding. Masalah ini tidak dianggap selesai hanya karena sitasi lain valid.

Lihat [rekap CSV](analysis/agent_eval_summary.csv), [transkrip JSONL](analysis/agent_transcripts.jsonl), dan [laporan evaluasi yang sudah tersedia](analysis/agent_transcripts_report.md). Uji konektivitas terpisah: `uv run --locked python -m analysis.smoke_test_gemini` memanggil API dan memperbarui `analysis/gemini_smoke_test.json`.

## Pemecahan masalah

| Gejala | Pemeriksaan/tindakan |
|---|---|
| `uv` tidak dikenali | Pasang uv dari dokumentasi resminya, lalu buka terminal baru |
| Python/dependensi tidak cocok | Gunakan Python 3.11 dan `uv sync --locked` |
| Key tidak ditemukan / 401 / 403 | Isi `.env`; periksa `GOOGLE_API_KEY` yang mungkin mengalahkan `GEMINI_API_KEY`, akses akun, dan kuota |
| `404 NOT_FOUND` Gemini | Periksa ID model untuk akun; atur `GEMINI_MODEL` atau `--model` |
| `429` / `503` | Retry terbatas; tunggu kuota/layanan pulih atau tambah jeda evaluasi |
| SQLite tidak ditemukan | Jalankan builder; `--db` harus berkas SQLite, bukan folder |
| Koleksi tidak ada / indeks kosong | Selesaikan ingestion; cocokkan `TOBA_CHROMA_DIR` dengan lokasi indeks |
| Model embedding gagal dimuat | Izinkan unduhan pertama; jangan aktifkan offline sebelum cache tersedia |
| Pesan `Could not reach the Hub` saat offline | Jika dilanjutkan dengan `Using cached commit hash` dan model berhasil dimuat, cache lokal sedang dipakai; ini bukan kegagalan chat |
| MCP timeout / terputus | Periksa path DB dan stderr; jalankan tes `tests/test_mcp_server.py`; sesuaikan timeout bila perlu |
| Pertanyaan wisata tidak terjawab | Sebutkan tempat/topik lebih spesifik; data dapat belum tersedia atau retrieval di bawah ambang |
| Paket `infeasible` | Periksa anggaran, wilayah, harga, dan 4 kategori kandidat; jangan mengganti harga kosong dengan nol |
| Karakter rusak saat redirect | Gunakan UTF-8; pada PowerShell setel `$env:PYTHONIOENCODING = 'utf-8'` |

## Data dan pengembang

### Struktur repositori

```text
chat.py                         # CLI pengguna
agent_core.py                   # Agen Gemini, routing, dan penghentian
mcp_server.py                   # Empat alat bisnis FastMCP
search.py / solver.py           # Mesin simbolik M1 / M2
src/
  build_operational_db.py       # JSONL bersih -> SQLite
  ingest.py / retriever.py      # Embedding, ChromaDB, pencarian
  preprocess*.py / chunking.py  # Pengolahan sumber M3
  mcp_client.py                # Klien MCP stdio dan allowlist
  guardrails.py                # Pengamanan masukan/keluaran
  citation_guard.py            # Registri bukti dan audit sitasi
  telemetry.py                 # Span, durasi, token
corpus/manifest.csv             # Metadata dokumen
corpus/raw/                     # PDF sumber
data/corpus/                   # Teks/JSONL bersih
data/chunks/                   # Chunk dan statistik dalam Git
data/chroma_db/                 # Dibangun lokal; diabaikan Git
data/toba_operational.db        # Dibangun lokal; diabaikan Git
analysis/                      # Evaluator, benchmark, artefak bukti
tests/                         # Tes M3 / M4
test_search.py / test_solver.py # Tes M1 / M2
docs/                          # Rencana milestone dan formulasi
data-needs/                    # Kebutuhan riset data tim
.env.example                   # Templat tanpa kunci
pyproject.toml / uv.lock        # Dependensi terkunci
```

### Pengayaan data oleh tim

Rujukan: [laporan kebutuhan data](data-needs/laporan_kebutuhan_data.md). Celah mencakup cakupan wilayah, harga/jam buka, fasilitas, transportasi, label halal, regulasi terbaru, provenance URL, dan FAQ sehari-hari. Fakta baru sebaiknya masuk ke **korpus RAG, SQLite, atau graf** sesuai jenisnya. Proyek saat ini tidak melatih ulang bobot Gemini; Q&A dapat dipakai untuk evaluasi, sedangkan fine-tuning merupakan pekerjaan terpisah.

Sesudah data berubah, tinjau sumber, tanggal, izin, dan metadata; bangun ulang artefak terkait dan evaluasi ulang. Builder/tes mengunci jumlah baseline, sehingga penambahan record memerlukan pembaruan kontrak jumlah serta fixture. Ingestion menggunakan **upsert**: chunk yang dihapus dari sumber tidak otomatis hilang dari indeks lama. Bangun indeks di direktori baru lalu verifikasi sebelum mengarahkannya ke CLI.

Dataset mentah berisi data pribadi tidak disertakan; pemakaian normal memakai data bersih. Pra-pemrosesan ulang dapat membutuhkan sumber mentah yang tidak ada pada clone publik.

### Modul akademik M1–M3

```console
uv run --locked python search.py
uv run --locked python solver.py
```

M1 memakai state `(node, visited_targets)`, UCS, dan A* dengan Haversine terskala. M2 memodelkan paket sebagai CSP/COP untuk meminimalkan biaya dengan batas anggaran dan kebutuhan UMKM. M3 memakai embedding multilingual 384 dimensi, word-aware chunking, dan HNSW cosine.

Rujukan: [model formal M2](docs/milestone2_formal_model.md), [rencana M3](docs/milestone3_plan.md), [rencana M4](docs/milestone4_plan.md), dan [benchmark retrieval](analysis/retrieval_benchmark_rerun.csv). Modul `analysis.sensitivity_analysis`, `analysis.benchmark`, `analysis.comparative_lexical`, `analysis.model_comparison`, serta `analysis.latency_benchmark` dijalankan dengan `uv run --locked python -m NAMA_MODUL`; sebagian mengunduh model tambahan atau menulis ulang CSV/grafik. Bedakan angka proyeksi skala dari pengukuran korpus aktual.

### Tim dan lisensi

| NIM | Nama | Fokus |
|---|---|---|
| 12S24003 | Michael Pratama Nasution | Arsitektur AI, model, formulasi, evaluasi |
| 12S24027 | Grasia Simanullang | Integrasi, antarmuka, ingestion, pengujian |
| 12S24042 | Ventyola Rohati Napitupulu | Kurasi data, regulasi/SOP, cleaning, chunking |

Kode berlisensi [MIT](LICENSE). Dokumen/dataset sumber mengikuti ketentuan penerbit masing-masing. PDF laporan milestone disusun oleh tim dan akan diperiksa kelengkapannya setelah tersedia.
