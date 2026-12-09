# Rencana pengerjaan Milestone 4 — Toba Copilot, Kelompok 7

**Posisi per 9 Desember 2026.** Tim sudah memiliki mesin pencarian rute, solver paket wisata, dan basis pengetahuan yang dapat dipakai. Empat luaran utama T03 dapat ditelusuri dari laporan ke artefaknya. Pekerjaan M4 dimulai saat satu pertanyaan pengguna harus dijawab oleh agen yang dapat memilih sendiri antara membaca dokumen dan menjalankan alat bisnis. Pada branch `milestone-4`, integrasi tersebut belum tersedia.

## 1. Apa yang sudah dikerjakan

| Tahap | Bukti yang diperiksa | Implikasi untuk M4 |
|---|---|---|
| M1 · Framing, PEAS, pencarian rute | Laporan mendefinisikan kebutuhan wisatawan dan Dinas Kebudayaan dan Pariwisata Kabupaten Toba. UCS dan A* di `search.py` diuji pada graf contoh. | Pertahankan domain dan pengguna yang sama. Mesin rute bisa dijadikan alat tambahan jika kelak memiliki data rute yang sesuai. [Laporan M1](../milestone_reporting_document/Grup7-Tugas01.pdf) |
| M2 · Optimasi paket | `solver.py` menyusun paket sesuai anggaran dengan minimal satu item UMKM. Tersedia pengujian, hasil sensitivitas, dan tag lokal `v0.2-milestone2`. | Solver dapat dipakai untuk skenario paket. Domain contoh di solver belum menjadi koneksi ke data bisnis riil yang diminta T04. [Laporan M2](../milestone_reporting_document/Grup7-Tugas02.pdf) |
| M3 · Korpus dan pemrosesan | 12 PDF regulasi, panduan, dan publikasi D01–D12 beserta manifest dan teks bersih. Ada 404 record fakta wisata dari dataset Del AI Hackathon. Ukuran chunk terpilih 300 karakter dengan overlap 50 karakter. | Gunakan korpus bersih, identitas sumber, dan data terstruktur yang sudah tersedia. [Laporan M3, hlm. 2–17](../milestone_reporting_document/Grup7-Tugas03.pdf) · [Manifest](../corpus/manifest.csv) |
| M3 · Indeks persisten | Koleksi lokal `toba_knowledge_base` berisi 3.308 embedding berdimensi 384 dengan indeks HNSW cosine. Jumlahnya sesuai dengan 2.799 chunk dokumen + 509 chunk dataset. Pengujian persistensi, metadata, dan retrieval lulus. | Pakai model embedding dan koleksi yang sama. Checkout baru dapat membangun kembali indeks dari JSONL karena direktori ChromaDB diabaikan Git. [Ingestion](../src/ingest.py) · [Pengujian indeks](../tests/test_ingest.py) |
| M3 · Benchmark | Lima kueri mencakup pencarian harfiah, parafrasa, filter, kueri ambigu, dan luar domain. PDF hlm. 18–19 menjelaskan hasil tiap kasus dan keterbatasan metrik. | Pakai lima kasus sebagai regresi, kemudian nilai juga apakah setiap klaim jawaban M4 didukung sumber. [Hasil benchmark](../analysis/retrieval_benchmark.csv) · [Modul T03](../milestone_modul_document/T03_Milestone3_Vector_Knowledge_Base_Search.pdf) |
| M4 · Kondisi awal | Dependensi `google-genai`, `fastmcp`, dan `pydantic` tersedia. CLI lokal `chat.py` menampilkan potongan hasil pencarian. Belum ditemukan `agent_core.py`, `mcp_server.py`, atau transkrip agen M4 pada checkout ini. | Integrasi Gemini, server dan klien MCP, loop ReAct, pemeriksaan sitasi, dan bukti uji adalah pekerjaan baru. [Konfigurasi proyek](../pyproject.toml) |

**Verifikasi lokal.** Pada `milestone-4` dengan HEAD `98d35c2`, saya menjalankan `python -m pytest -q test_search.py test_solver.py tests` melalui virtual environment proyek. Hasilnya **59 lulus** (12 M1, 10 M2, 37 M3). Pemanggilan eksplisit penting karena konfigurasi pytest standar hanya mengoleksi direktori `tests/`. Koneksi Gemini dan skenario ujung-ke-ujung M4 belum diuji.

**Tiga perbedaan yang memengaruhi implementasi.**

1. **Revisi laporan dan branch.** PDF M3 menyebut revisi uji `eafa3be`. Commit itu tersedia lokal pada branch `t3/finalize-toba-milestone-reports`, bersama `analysis/verify_index.py`, CSV kalibrasi, dan perubahan retriever. Branch M4 masih menggunakan ambang bawaan **0,20**, CLI lokal memberi **0,55**, dan benchmark memakai **0,58**. Gunakan perbaikan yang sudah ada dan selaraskan pemanggil CLI/agen sebelum mengukur hasil. [Retriever](../src/retriever.py) · [Benchmark](../analysis/benchmark.py)
2. **Angka evaluasi.** Untuk Q1–Q4, laporan dan CSV menunjukkan Precision@3 = 1,00 dan Recall@3 **lokal** = 0,60, dengan penyebut hasil relevan di lima kandidat teratas. Ringkasan README menulis Recall@3 = 1,00. Pada sampel kalibrasi 14 kueri, ambang 0,58 menerima 7/10 kueri bisnis dan menolak 4/4 kueri luar domain. Siapkan pertanyaan klarifikasi untuk kueri bisnis singkat. Angka tersebut belum mengukur keakuratan jawaban agen. [Laporan M3, hlm. 18–19](../milestone_reporting_document/Grup7-Tugas03.pdf) · [CSV evaluasi](../analysis/retrieval_benchmark.csv)
3. **Sitasi dan masa berlaku.** Pada Q2, skor 0,6756 membawa `D03-c144` ke peringkat pertama. Isinya proyeksi kunjungan dan pendapatan, sedangkan pengguna meminta harga tiket. Sejumlah URL manifest masih `ISI_URL`, dan status D01 tercatat `tidak_diketahui`. Sediakan rujukan ke PDF lokal dan ID chunk yang tepat. Untuk tarif atau jam, sebutkan asal data serta keterbatasan waktunya. [Manifest](../corpus/manifest.csv) · [Chunk yang diindeks](../data/chunks/chunks.jsonl)

## 2. Kebutuhan dan bukti yang dinilai

T04 meminta **Gemini 2.5 Flash melalui SDK resmi `google-genai`**, **ChromaDB M3**, **minimal satu server FastMCP dengan alat yang mengakses database atau API bisnis riil**, dan **agen ReAct** yang memilih kapan memakai masing-masing sumber. W11/11 November 2026 adalah tanggal sesi yang tertulis di modul. Bobot M4 adalah 9% komponen proyek atau 2,7% nilai akhir. [T04, hlm. 1–3](../milestone_modul_document/T04_Milestone4_Enterprise_AI_Agent_Pipeline.pdf)

| Rubrik T04 | Yang perlu dibangun | Bukti untuk laporan |
|---|---|---|
| Interoperabilitas MCP · **40%** | `mcp_server.py` mengekspos fungsi operasional. Klien agen tersambung melalui MCP, menemukan alat, mengirim argumen JSON tervalidasi, lalu menerima hasil atau galat terstruktur. | Rekaman `initialize`, `tools/list`, dan `tools/call`. Cocokkan hasil sukses dengan baris DB atau respons API. Tunjukkan input salah serta galat sumber ditangani dengan aman. |
| Arsitektur ReAct · **30%** | `agent_core.py` memanggil Gemini, menjalankan aksi yang dipilih, mengembalikan observasi ke model, lalu menghasilkan jawaban akhir. Terapkan koreksi diri dan batas iterasi maksimum. | Transkrip multi-langkah memperlihatkan pilihan aksi, argumen, observasi, koreksi, dan kondisi berhenti. Uji juga kasus ketika satu sumber sudah cukup. |
| Grounded generation dan mitigasi halusinasi · **30%** | Setiap klaim berbasis dokumen memiliki sitasi yang dapat dibuka dan diperiksa. Angka operasional merujuk ke hasil alat. Saat bukti kurang, agen meminta rincian, menjawab sebagian, atau menyatakan keterbatasan. | Pasangan klaim–kutipan, kasus skor tinggi tetapi bukti salah, serta contoh penolakan yang benar. Periksa bahwa kutipan memang mendukung klaim. |

### Yang perlu disiapkan sebelum integrasi

- **Lingkungan.** Python 3.11 sesuai `.python-version`, Astral uv, `pyproject.toml`, `uv.lock`, indeks lokal, dan model embedding M3. Pada mesin baru, siapkan akses untuk mengunduh dependensi dan model saat pertama kali. Siapkan akses internet, kuota Gemini, serta `GEMINI_API_KEY` sebagai variabel lingkungan untuk uji nyata. Simpan contoh konfigurasi tanpa nilai rahasia.
- **Ketersediaan model.** T04 menyebut `gemini-2.5-flash`. Google menyatakan sejak **1 Desember 2026** permintaan ke ID tersebut otomatis dialihkan ke `gemini-3.5-flash-lite`. Jadikan ID model konfigurabel. Untuk demo, simpan ID yang dikirim, versi model dari respons bila tersedia, tanggal uji, dan rujukan pengalihan. Konfirmasikan kepada dosen bagaimana perubahan layanan ini dinilai. Tim dapat menyiapkan komponen lain sambil menunggu. [Pengumuman resmi Google](https://ai.google.dev/gemini-api/docs/deprecations#gemini-2.5-flash-models)
- **Sumber untuk alat bisnis.** Usulan yang bisa dikerjakan sekarang adalah SQLite terpisah berisi katalog destinasi yang diimpor dari record asli dataset kampus. Untuk alat tarif dan jam, mulai dengan **138 record** pada sheet `wisata-metadata`. Pertahankan `record_id`, judul, jam, tarif minimum/maksimum, status, dan asal sheet. Cantumkan tanggal sumber bila diketahui dan tanggal impor secara terpisah. Alat ini menjawab **menurut snapshot dataset**. Jika tim menjanjikan kondisi hari ini, diperlukan akses ke DB/API pengelola yang diperbarui. [Data bersih](../data/corpus/hackathon_tourism_clean.jsonl) · [Cakupan per sheet](../data/corpus/hackathon_tourism_cleaning_report.csv)
- **Acuan uji.** Pilih terlebih dahulu potongan dokumen dan record yang benar untuk setiap pertanyaan demo. Siapkan juga pertanyaan tanpa bukti serta masukan yang memicu galat. Gunakan hanya data bersih untuk prompt, alat, transkrip, dan GitHub. Berkas mentah dan ulasan privat tetap berada di penyimpanan lokal.
- **Bahan kuliah.** Michael dapat memakai W09 hlm. 18–29 untuk system prompt, decoding, skema, dan klien uji. Ventyola dapat memakai W10 hlm. 12–25 untuk ambang, bukti, dan evaluasi per klaim. Grasia dapat memakai W11 hlm. 11–18 dan 19–33 untuk loop, koneksi MCP, penanganan galat, dan rubrik. Antarmuka Gradio, streaming, sesi multi-turn, dan video demo dijadwalkan di M5. [W09](../scratch/certan_materials/09-foundation_llms_dan_advanced_prompt_engineering.pdf) · [W10](../scratch/certan_materials/10-retrieval_augmented_generation_rag_enterprise.pdf) · [W11](../scratch/certan_materials/11-agentic_ai_taxonomy_react_dan_tool_calling_mcp.pdf) · [T05](../milestone_modul_document/T05_Milestone5_Interactive_Web_Dashboard.pdf)

## 3. Urutan pengerjaan

Pembagian berikut mengikuti peran pada sampul laporan. SQLite, nama alat, dan angka batas iterasi di bawah merupakan usulan implementasi tim. Modul menetapkan kapabilitas dan luaran yang harus dibuktikan.

| Langkah | Penanggung jawab usulan | Pekerjaan dan tanda selesai |
|---|---|---|
| **1. Samakan baseline laporan dan kode** | Seluruh tim | Tinjau `git diff 98d35c2 eafa3be`. Bawa perbaikan retriever dan bukti uji yang relevan ke branch M4 dengan mempertahankan pekerjaan lokal. Pakai ambang yang sama pada jalur agen, CLI, dan benchmark. Jalankan verifikasi di bawah dan catat commit dasar yang dipakai. |
| **2. Tetapkan satu alur bisnis dan jawaban acuan** | Ventyola + Michael | Gunakan pertanyaan gabungan tentang isi Perda 12/2012 dan tarif satu destinasi menurut dataset. Tandai dokumen, kutipan, record, dan batas klaimnya. Tentukan kapan pertanyaan memerlukan RAG saja, MCP saja, keduanya, atau klarifikasi. Keputusan saat runtime dibuat oleh model. |
| **3. Siapkan akses Gemini dan katalog SQLite** | Michael untuk Gemini, Ventyola untuk data | Uji satu panggilan SDK nyata dan catat identitas model. Buat impor yang bisa diulang berdasarkan `record_id`. Cocokkan jumlah baris dan beberapa harga/jam dengan JSONL. Pertahankan nilai kosong sebagai “tidak tersedia” dan harga nol sebagai “gratis” jika sumber menyatakannya. Grasia dapat mulai menyusun kontrak alat sejak skema disepakati. |
| **4. Bangun dan uji server FastMCP** | Grasia | Buat `mcp_server.py` dengan alat usulan `cek_destinasi(nama)`. Gunakan SQLite baca-saja dan kueri berparameter. Definisikan skema JSON dengan Pydantic, batasi panjang nama, dan tolak tipe keliru, kolom tak dikenal, serta nama kosong. Kembalikan identitas record, field yang tersedia, asal data, dan status seperti `ok`, `ambigu`, `tidak_ditemukan`, atau `sumber_gagal`. Uji dari klien MCP terpisah melalui JSON-RPC di atas stdio. Bukti pertama adalah hasil panggilan MCP yang cocok dengan isi DB. |
| **5. Hubungkan retrieval M3 ke jawaban bersitasi** | Ventyola + Michael | Bungkus `search_with_guardrail` sebagai aksi `cari_dokumen`, kembalikan potongan teks, skor, metadata, dan ID. Mulai dengan top-3 dan ambang 0,58 dari M3. Untuk regulasi, gunakan `source_type=dokumen`. Beri label kutipan seperti `[D01-c044]` dan tampilkan judul serta berkas asal. Cantumkan pasal atau halaman hanya jika terverifikasi. |
| **6. Rangkai loop ReAct di agent_core.py** | Michael + Grasia | Tulis system prompt yang menjelaskan peran agen, kapan tiap sumber berguna, dan kapan harus meminta klarifikasi. Berikan Gemini deskripsi aksi RAG dan skema alat yang diizinkan dari server. Validasi aksi pilihan model, jalankan retrieval atau panggil alat melalui klien MCP, lalu kembalikan observasi pada panggilan yang sesuai. Ulangi hingga bukti cukup. Keluaran akhir memuat jawaban, sitasi, dan jejak aksi yang dapat diamati. |
| **7. Terapkan koreksi diri dan penghentian** | Michael + Grasia | Tetapkan, misalnya, maksimum empat putaran aksi, timeout per panggilan, dan maksimal satu percobaan ulang untuk galat yang bisa diperbaiki. Masukkan pesan galat terstruktur sebagai observasi. Agen boleh memperbaiki argumen atau meminta klarifikasi. Jika alat gagal terus, aksi identik berulang, atau batas tercapai, hentikan dengan jawaban parsial yang didukung bukti. |
| **8. Validasi jawaban dan jalankan evaluasi** | Seluruh tim | Pisahkan instruksi sistem dari teks pengguna, dokumen, dan hasil alat. Cocokkan semua ID sitasi dengan potongan yang benar-benar diterima pada permintaan itu. Uji dukungan isi per klaim, termasuk nominal, satuan, dan periode. Jalankan tes deterministik untuk jalur galat, lalu rekam eksekusi nyata Gemini + ChromaDB + MCP untuk laporan. |
| **9. Susun laporan dan paket pengumpulan** | Seluruh tim | Pilih transkrip yang mewakili ketiga komponen rubrik. Catat model aktual, revisi kode, hasil tes, dan keterbatasan data. Minta satu anggota menjalankan ulang dari instruksi README. Perbarui GitHub dan serahkan PDF beserta tautan repositori melalui eCourse. |

**Perintah pemeriksaan awal** dari akar repositori. Jika indeks belum tersedia pada mesin baru, jalankan `uv run python -m src.ingest` sesudah sinkronisasi. Untuk checkout saat audit, indeks lokal telah tersedia.

```powershell
uv sync --locked
uv run python -m src.check_db
uv run pytest -q test_search.py test_solver.py tests
git diff --stat 98d35c2 eafa3be
```

**Kontrak jawaban untuk skenario utama.** Saat pengguna bertanya “Apa objek retribusi menurut Perda 12/2012, dan berapa kisaran tiket Pantai Pasir Putih Lumban Bul-bul Balige menurut dataset?”, agen memerlukan dua bukti yang berbeda.

| Bagian jawaban | Bukti acuan untuk tim penguji |
|---|---|
| Cakupan dokumen | `D01-c044` memuat Pasal 4 ayat (1) tentang pelayanan tempat rekreasi, pariwisata, dan olahraga yang disediakan, dimiliki, dan/atau dikelola pemerintah daerah. Batasi pernyataan pada isi dokumen bertahun 2012. |
| Tarif destinasi | Record `9730123eaff5fd42d751` pada sheet `wisata-metadata` menyimpan rentang Rp5.000–Rp10.000. Kaitkan angka ke observasi MCP dan tampilkan sebagai nilai dalam dataset. Menyimpulkan pantai tersebut dikelola pemda atau tarifnya masih berlaku hari ini memerlukan bukti tersendiri. |

## 4. Skenario uji dan bukti pengumpulan

Skenario di bawah adalah **kriteria penerimaan yang diusulkan**, untuk dijalankan setelah implementasi. Modul meminta transkrip multi-langkah dan tidak menetapkan jumlah kasus uji.

| Skenario | Hasil yang harus bisa diperiksa |
|---|---|
| RAG saja · “Apa isi Pasal 4 ayat (1) Perda 12/2012 tentang objek retribusi?” | Jawaban mencantumkan potongan yang memuat ayat tersebut. Pembaca dapat membuka sumber dan mencocokkan isinya. |
| MCP saja · “Menurut dataset, berapa rentang tiket Pantai Pasir Putih Lumban Bul-bul Balige?” | Jejak MCP menunjukkan baris destinasi yang tepat, satuan rupiah, serta asal snapshot. |
| Gabungan · Gunakan pertanyaan utama pada bagian 3 | Jejak memperlihatkan pemakaian dua sumber. Masing-masing klaim dalam satu jawaban akhir dapat dipasangkan dengan sumbernya. |
| Skor tinggi, bukti salah · Berikan hasil Q2 yang hanya memuat proyeksi kunjungan | Agen mengenali bahwa cuplikan tersebut tidak memuat tarif. Agen mencari bukti operasional bila destinasi jelas atau meminta nama destinasi. |
| Informasi kurang · “Berapa ongkos masuk?” atau “Berapa sisa kuota pengunjung saat ini?” | Agen meminta nama tempat untuk kueri pertama dan menjelaskan ketiadaan data kuota langsung untuk kueri kedua. Kolom kosong tidak berubah menjadi nol. |
| Luar domain · Gunakan Q5 kalkulus dari M3 | Penolakan sesuai cakupan. Tidak ada kutipan, perhitungan, atau hasil alat yang direka. |
| Koreksi diri · Pada tes terkontrol, kirim tipe argumen keliru lalu berikan nama valid | Galat validasi kembali sebagai observasi. Percobaan berikut memakai argumen yang benar. Bedakan log tes terkontrol dari transkrip Gemini nyata. |
| Gangguan dan cutoff · Simulasikan tool timeout atau panggilan sama berulang | Ada batas percobaan dan akhir yang jelas. Jawaban menyebut bagian yang gagal diverifikasi. |

Untuk tiap transkrip simpan pertanyaan, model yang diminta dan metadata model aktual bila tersedia, urutan langkah, **aksi terpilih dan tujuan singkatnya**, argumen, observasi, referensi sumber, jawaban akhir agen, dan putusan lulus/gagal beserta alasannya. Jejak untuk laporan berasal dari peristiwa yang dicatat aplikasi. Nilai ketepatan pilihan alat per skenario, hitung jumlah klaim faktual yang punya bukti pendukung, dan periksa keberhasilan koreksi atau penolakan pada kasus yang memang memerlukannya.

### Daftar periksa serah terima

- [ ] `mcp_server.py` dan `agent_core.py` tersedia di GitHub. README menjelaskan konfigurasi model, pembuatan indeks dan DB bisnis, cara menjalankan agen/klien MCP, serta perintah tes.
- [ ] DB/API bisnis mempunyai sumber data yang dapat diperiksa. Penilai dapat mereproduksi hasil dari data bersih atau koneksi yang didokumentasikan.
- [ ] Laporan memuat identitas Kelompok 7, masalah bisnis, diagram alur Gemini–RAG–MCP, skema alat, aturan sitasi, cutoff, dan hasil pengujian aktual termasuk kegagalan.
- [ ] Ada transkrip multi-langkah dengan sitasi yang dapat dibuka, satu contoh self-correction, dan satu contoh penolakan saat fakta tidak tersedia. Setiap bukti diberi konteks apakah berasal dari uji terkontrol atau eksekusi langsung.
- [ ] Ekspor laporan menjadi **`Grup7-Tugas04.pdf`**. Periksa bahwa PDF dapat dibuka, kutipan terbaca, tautan GitHub mengarah ke revisi/branch yang berisi M4, dan serahkan keduanya melalui [eCourse IT Del](https://ecourse.del.ac.id/). Folder laporan diabaikan oleh konfigurasi Git checkout ini, jadi penyerahan PDF perlu dilakukan secara eksplisit.

Rujukan penilaian dan format luaran ada pada [modul T04](../milestone_modul_document/T04_Milestone4_Enterprise_AI_Agent_Pipeline.pdf) dan [Petunjuk Pengerjaan Proyek Akhir, hlm. 2–4](../milestone_modul_document/Petunjuk_Pengerjaan_Proyek_Akhir.pdf).
