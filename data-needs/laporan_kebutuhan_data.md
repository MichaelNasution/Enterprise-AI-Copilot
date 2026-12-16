# Laporan Audit Kebutuhan Data (*Data Needs & Research Gap*) — Toba Copilot

> **Tanggal Audit:** 9 Desember 2026  
> **Scope Proyek:** Enterprise AI Assistant & Decision Support System untuk Kawasan Pariwisata Danau Toba (*Toba Copilot* — Kelompok 7, 10S3001 Kecerdasan Buatan, IT Del)  
> **Status Repositori Saat Audit:** Branch `milestone-4` (commit `f973bc7`, 114/114 pytest lulus, evaluasi live Golden Set 11/12 PASS). Dokumen ini murni laporan audit riset; tidak ada kode atau data proyek yang diubah.

---

## 1. Pemahaman Scope Proyek & Cara Memasukkan Data Baru

Berdasarkan `README.md`, `corpus/manifest.csv`, `mcp_server.py`, `search.py`, `solver.py`, dan `agent_core.py`, **Toba Copilot** melayani dua kelompok pengguna utama dalam domain **pariwisata, perencanaan perjalanan, UMKM lokal, dan regulasi kawasan Danau Toba**:

1. **Wisatawan** — bertanya tentang harga tiket masuk, jam buka/tutup, lokasi & fasilitas destinasi/hotel/restoran, kuliner halal/non-halal khas Batak, transportasi & jadwal kapal feri, rekomendasi paket wisata hemat berbasis anggaran + UMKM, rute perjalanan terpendek, keselamatan wisata, dan agenda/budaya lokal.
2. **Pemangku Kebijakan / Dinas Pariwisata & Pengelola** — bertanya tentang dasar hukum retribusi, standar layanan CHSE/pondok wisata, rencana induk (RIPPARDA/Perpres 89/2024), statistik kunjungan BPS, serta keterlibatan UMKM lokal.

### Catatan Arsitektur: *Knowledge Enrichment* vs *Fine-Tuning*
Karena Toba Copilot menggunakan arsitektur **Agentic RAG + FastMCP + Mesin Simbolik (M1/M2)**, penambahan data baru paling efektif dimasukkan melalui **4 jalur** berikut (bukan sekadar melatih ulang bobot LLM):
- **Jalur 1 — Korpus Dokumen (`corpus/` → ChromaDB):** Untuk regulasi terbaru, SOP, statistik BPS, panduan budaya/event, dan dokumen FAQ (dapat disitasi dengan ID chunk `[Dxx-cyyy]`).
- **Jalur 2 — Basis Data Operasional (`data/corpus/hackathon_tourism_clean.jsonl` → `data/toba_operational.db`):** Untuk fakta terstruktur destinasi, hotel, restoran, kuliner, transportasi, tarif, jam operasional, dan verifikasi UMKM yang dibaca 4 alat FastMCP.
- **Jalur 3 — Graf Rute (`search.py`):** Untuk penambahan simpul destinasi/pelabuhan/bandara, jarak antar-simpul, moda transportasi, dan estimasi waktu tempuh.
- **Jalur 4 — Dataset Q&A / *Fine-Tuning* & *Golden Set* (Opsional):** Kumpulan pasangan pertanyaan bahasa sehari-hari, jalur alat ideal, sitasi, dan jawaban rujukan untuk evaluasi massal atau *supervised fine-tuning* (SFT) / *prompt tuning*.

---

## 2. Audit Kuantitatif Kondisi Data Saat Ini (Fakta dari Repositori)

Hasil pemindaian langsung terhadap `data/toba_operational.db`, `corpus/manifest.csv`, `search.py`, `analysis/threshold_rerun.csv`, dan `analysis/agent_eval_summary.csv`:

### 2.1 Celah pada Basis Data Operasional (`data/toba_operational.db` — 404 Record)

| `record_type` | Jumlah | Harga `NULL` | Gratis (`Rp0`) | Tanpa Jam Buka | Tanpa Alamat | Tanpa Rating | Tanpa Koordinat | Tanpa Kabupaten | Tanpa Fasilitas | Tanpa Deskripsi | Indikasi UMKM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `attraction` | 152 | 16 | 82 | 10 | 3 | 37 | 14 | 39 | **152 (100%)** | 138 | 31 |
| `restaurant` | 148 | 23 | 0 | **147 (99.3%)** | 0 | 1 | 0 | 4 | **142 (95.9%)** | **148 (100%)** | 92 |
| `destination_operations` | 40 | 40 | 0 | 1 | 0 | 40 | 40 | **39 (97.5%)** | 6 | 40 | 0 |
| `accommodation` | 36 | 8 | 0 | **18 (50.0%)** | 0 | 1 | 0 | 1 | 6 | **36 (100%)** | 11 |
| `transport` | 16 | **16 (100%)** | 0 | 0 | **16 (100%)** | 16 | 16 | **16 (100%)** | 16 | 0 | 2 |
| `local_food` | 12 | **12 (100%)** | 0 | 12 | 12 | 12 | 12 | **12 (100%)** | 12 | 0 | 12 |
| **Total** | **404** | **115 (28.5%)** | **82** | **188 (46.5%)** | **31** | **107** | **82** | **111 (27.5%)** | **334 (82.7%)** | **362 (89.6%)** | **148** |

**Ketimpangan Sebaran Wilayah (8 Kabupaten KSPN Danau Toba):**

| Kabupaten KSPN Danau Toba | Total Record | `attraction` | `accommodation` | `restaurant` | `destination_operations` | Dampak pada Chat Pengguna |
|---|---:|---:|---:|---:|---:|---|
| Toba | 130 | 39 | 25 | 65 | 1 | Paling lengkap; optimasi paket M2 berjalan baik. |
| Samosir | 100 | 36 | 8 | 56 | 0 | Cukup baik, tetapi akomodasi masih terbatas (8). |
| Simalungun | 39 | 16 | **1** | 22 | 0 | Hanya 1 hotel; pilihan paket sangat sempit. |
| Humbang Hasundutan | 14 | 14 | **0** | **0** | 0 | **Tidak bisa** menyusun paket M2 (`infeasible`). |
| Tapanuli Utara | 10 | 8 | **1** | **1** | 0 | Sangat minim; tidak mencerminkan wisata sekitar Silangit/Tarutung/Muara. |
| **Karo** | **0** | 0 | 0 | 0 | 0 | **Buta total** (Air Terjun Sipiso-piso, Tongging, Bukit Gajah Bobok tidak ada). |
| **Dairi** | **0** | 0 | 0 | 0 | 0 | **Buta total** (Silahisabungan, Taman Wisata Iman tidak ada). |
| **Pakpak Bharat** | **0** | 0 | 0 | 0 | 0 | **Buta total** (tidak ada satu pun data). |
| *Tidak terpetakan (`NULL`)* | **111** | 39 | 1 | 4 | 39 | 27,5% record (termasuk seluruh 16 transport & 12 kuliner) **hilang** saat filter kabupaten. |

### 2.2 Celah pada Graf Rute (`search.py` — Milestone 1)
- Graf saat ini hanya memiliki **7 simpul** (`Ambarita`, `Balige`, `Bukit_Pahoda`, `Desa_Ulos_Meat`, `Muara`, `Parapat`, `Tomok`) dan **10 sisi** jarak statis.
- Seluruh destinasi ikonik dan simpul transit utama lain (**Bandara Silangit**, **Pelabuhan Ajibata**, **Pelabuhan Tigaras**, **Simanindo**, **Pangururan**, **Tuktuk Siadong**, **Bukit Holbung**, **Sibeabea**, **Menara Pandang Tele**, **Air Terjun Efrata**, **Lumban Bul-bul**, **Sipinsur**, **Tongging/Sipiso-piso**, **Laguboti**, **Porsea**, **Medan/Kualanamu**) **belum ada di graf**, sehingga pertanyaan rute ke tempat-tempat tersebut otomatis gagal (`ToolError`).
- Graf belum menyimpan **waktu tempuh (menit/jam)**, **jenis moda (darat vs feri)**, maupun **estimasi ongkos perjalanan**.

### 2.3 Celah pada Korpus Regulasi, SOP & Statistik (`corpus/manifest.csv` — 12 Dokumen)
1. **Regulasi Retribusi Usang (`D01`):** Satu-satunya Perda retribusi wisata adalah **Perda Kab. Toba Samosir No. 12 Tahun 2012** (`status = tidak_diketahui`, berusia 14 tahun) yang kemungkinan sudah digantikan oleh **Perda PDRD Kab. Toba 2023/2024** pasca UU No. 1/2022 (HKPD). Belum ada Perda retribusi untuk 7 kabupaten lainnya.
2. **Panduan CHSE Usang & Terbatas (`D06`, `D07`):** Edisi pandemi Covid-19 tahun 2020 dan hanya mencakup Hotel & Restoran — belum ada standar untuk **Daya Tarik Wisata (DTW)**, **Wisata Tirta/Danau**, dan **Homestay/Desa Wisata** pasca-pandemi.
3. **Statistik & RIPPARDA Tidak Merata (`D04`, `D10`, `D11`):** Statistik BPS Pariwisata (`D10`) hanya 11 halaman untuk Kab. Toba; RIPPARDA hanya Toba & Samosir. Enam kabupaten KSPN lain tidak tercakup.
4. **Metadata URL Tidak Lengkap:** 7 dari 12 dokumen (`D04`, `D05`, `D06`, `D07`, `D08`, `D09`, `D11`) masih memiliki placeholder `ISI_URL` di `corpus/manifest.csv`.
5. **Kualitas OCR & Celah Retrieval (`S06` & `threshold_rerun.csv`):**
   - `D01` berasal dari PDF dua kolom sehingga urutan pasal terpecah saat ekstraksi teks.
   - Pada evaluasi live **S06**, kueri *"Perpres 89 2024 tarif tiket masuk pantai 2029"* mencatat `top_similarity = 0.5777` (tepat di bawah ambang `0.58`), sehingga AI tidak mendapatkan bukti dokumen untuk menjelaskan batas kewenangan Perpres vs Perda.
   - Pada kalibrasi `analysis/threshold_rerun.csv`, 3 dari 10 kueri bisnis singkat sehari-hari (*"Di mana bisa bermalam?"* `0.4397`, *"Berapa ongkos masuk?"* `0.5068`, *"Tempat bermalam untuk keluarga"* `0.5134`) tertolak di ambang `0.58` karena korpus didominasi bahasa hukum formal tanpa dokumen FAQ/panduan praktis.

---

## 3. Pertanyaan Umum Pengguna yang Belum Bisa Dijawab Toba Copilot

Berikut adalah pertanyaan wajar dalam scope pariwisata Danau Toba yang saat ini **gagal dijawab, terjawab parsial, atau harus ditolak AI karena datanya belum tersedia**:

| Kategori Pertanyaan Chat Pengguna | Contoh Pertanyaan Umum | Kondisi AI Saat Ini | Akar Kekurangan Data |
|---|---|---|---|
| **Transportasi & Feri Danau Toba** | *"Berapa tarif feri Ajibata–Ambarita untuk mobil dan penumpang? Bagaimana cara pesan tiket Ferizy?"* | Tidak bisa menjawab tarif & cara pesan. | 16/16 data `transport` punya `harga = NULL`, tanpa rute pelabuhan asal–tujuan & tanpa panduan Ferizy. |
| **Akses dari Bandara / Kota Luar** | *"Bagaimana rute dan biaya dari Bandara Silangit atau Kualanamu ke Balige / Parapat / Samosir?"* | Rute gagal (`ToolError`), biaya tidak diketahui. | Bandara Silangit & Kualanamu tidak ada di graf M1 maupun data tarif transportasi. |
| **Kuliner Halal / Non-Halal** | *"Rekomendasikan kuliner khas Batak atau rumah makan halal di Balige dan Samosir."* | Tidak bisa memfilter halal secara akurat (berisiko menyarankan makanan non-halal atau menebak). | Tidak ada kolom `halal_status` pada 148 restoran dan 12 makanan lokal; 12 `local_food` tanpa lokasi/harga. |
| **Jam Buka Restoran & Check-in Hotel** | *"Restoran X buka sampai jam berapa? Hotel Y jam check-in-nya pukul berapa?"* | Hampir selalu kosong (`tidak tercatat di dataset`). | 147/148 restoran (99,3%) & 18/36 hotel (50%) tidak memiliki `operational_hour`. |
| **Fasilitas Destinasi** | *"Apakah di Pantai Lumban Bul-bul atau Bukit Holbung ada toilet, parkir bus, musala, atau akses kursi roda?"* | Tidak bisa menjawab. | 152/152 `attraction` (100%) memiliki `fasilitas = NULL`. |
| **Wisata Karo, Dairi, Pakpak Bharat & Paket Humbahas** | *"Susunkan paket wisata murah di sekitar Air Terjun Sipiso-piso / Tongging atau Humbang Hasundutan."* | Tidak ditemukan / `infeasible`. | Karo, Dairi, Pakpak Bharat = 0 record; Humbahas = 0 hotel & 0 restoran. |
| **Rute ke Destinasi Populer** | *"Carikan rute terpendek dari Balige ke Bukit Holbung, Sibeabea, dan Menara Pandang Tele."* | `ToolError` (simpul tidak dikenal). | Graf M1 hanya berisi 7 simpul. |
| **Tarif Retribusi Resmi Terbaru (2024–2026)** | *"Berapa tarif retribusi objek wisata resmi Pemkab Toba atau Pemkab Samosir tahun 2025/2026?"* | Hanya bisa merujuk Perda 2012 (usang) atau snapshot dataset lama. | Perda PDRD 2023/2024 terbaru (pasca UU HKPD) untuk Toba & 7 kabupaten belum ada di korpus. |
| **Keselamatan Pelayaran & Kontak Darurat** | *"Apa aturan keselamatan naik kapal kayu di Danau Toba dan nomor darurat SAR/rumah sakit terdekat?"* | Tidak ditemukan di korpus. | Belum ada SOP keselamatan pelayaran danau (Dishub/KSOPP/BPODT) dan direktori kontak darurat. |
| **Event, Budaya & Waktu Terbaik Berkunjung** | *"Kapan jadwal Festival Danau Toba / Aquabike tahun ini? Bulan apa cuaca terbaik ke Toba? Apa etika berkunjung ke situs adat Batak?"* | Tidak ditemukan di korpus. | Belum ada kalender event, panduan cuaca/musim, dan panduan budaya/etiket lokal. |
| **UMKM Terverifikasi & Sentra Oleh-oleh** | *"Di mana sentra tenun Ulos atau kopi Toba UMKM resmi binaan Dinas Koperasi?"* | Hanya berbasis indikasi kata kunci (`is_umkm`), bukan data terverifikasi. | Belum ada direktori resmi UMKM pariwisata & sentra oleh-oleh dari Dinas Koperasi/UMKM. |

---

## 4. Daftar Lengkap Kebutuhan Data untuk Riset Tim (Berbasis Prioritas)

### Prioritas P0 — Kritis (Wajib Diriset Lebih Dulu; Dampak Terbesar pada Chat & Evaluasi)

| Kode | Jenis Data yang Dibutuhkan | Target Jalur Input | Rincian Atribut / Isi yang Harus Dikumpulkan | Sumber Riset Resmi yang Disarankan |
|---|---|---|---|---|
| **DN-01** | **Perda PDRD Terbaru (2023–2025) Kab. Toba & Kab. Samosir** | `corpus/` (PDF/TXT → ChromaDB) | Perda Pajak Daerah dan Retribusi Daerah (pengganti Perda 12/2012 pasca UU No. 1/2022 HKPD), khususnya lampiran tarif retribusi tempat rekreasi, pariwisata, dan olahraga. | JDIH Kab. Toba (`jdih.tobakab.go.id`), JDIH Kab. Samosir, BPK RI (`peraturan.bpk.go.id`). |
| **DN-02** | **Tarif, Jadwal & Prosedur Transportasi + Feri Danau Toba** | `data/toba_operational.db` (`transport`) + `corpus/` (panduan) | Lintas penyeberangan (Ajibata–Ambarita, Tigaras–Simanindo, Balige–Onan Runggu, Muara–Sipincur), tarif penumpang & kendaraan per golongan, jadwal keberangkatan, cara pesan Ferizy, serta tarif & rute shuttle/bus Bandara Silangit ↔ Balige/Parapat/Pangururan dan Medan ↔ Parapat/Balige. | ASDP Indonesia Ferry / Ferizy (`ferizy.com`), Dishub Sumut, pengumuman resmi KSOPP Danau Toba, DAMRI Bandara Silangit. |
| **DN-03** | **Lengkapi Kolom Hilang pada 404 Record Operasional Saat Ini** | `data/corpus/hackathon_tourism_clean.jsonl` → `data/toba_operational.db` | (1) Isi `kabupaten` pada **111 record `NULL`**; (2) Isi `operational_hour` pada restoran utama (**147 `NULL`**) & hotel (**18 `NULL`**); (3) Isi `harga_min`/`harga_max` pada **115 record `NULL`** (tetap bedakan `NULL` vs `Gratis`); (4) Isi `fasilitas` dasar (`parkir`, `toilet`, `musala`, `wifi`, `akses_difabel`) pada destinasi utama (**152 `NULL`**); (5) Tambahkan `tanggal_verifikasi` & `status` aktif untuk 82 record berstatus `NULL`. | Situs resmi Dispar Kab. Toba/Samosir, Google Maps / profil bisnis resmi (tanpa menyalin ulasan/nama pengguna pribadi), brosur resmi pengelola. |
| **DN-04** | **Label Halal / Non-Halal & Lokasi Rekomendasi Kuliner** | `data/toba_operational.db` (`restaurant` & `local_food`) | Tambahkan kolom terstruktur `halal_status` (`halal_tersertifikasi`, `muslim_friendly`, `non_halal`, `tidak_diketahui`) pada 148 restoran dan 12 makanan lokal (memisahkan jelas mis. Saksang/BPK/Tanggo-tanggo vs Naniura/Arsik/Mie Gomak halal), plus kisaran harga & kabupaten pada 12 `local_food`. | BPJPH (`info.halal.go.id`), MUI Sumut, situs resmi restoran / Dispar. |
| **DN-05** | **Perluasan Graf Rute M1 (`search.py`)** | `search.py` (graf berbobot) | Perluas dari 7 simpul menjadi **20–25 simpul utama**: tambahkan `Bandara_Silangit`, `Pelabuhan_Ajibata`, `Pelabuhan_Tigaras`, `Simanindo`, `Pangururan`, `Tuktuk_Siadong`, `Bukit_Holbung`, `Sibeabea`, `Menara_Pandang_Tele`, `Air_Terjun_Efrata`, `Lumban_Bulbul`, `Laguboti`, `Porsea`, `Sipinsur`, `Tongging_Sipisopiso`, `Tarutung`, `Taman_Eden_100`. Catat jarak riil (km), estimasi waktu tempuh (menit), moda (`darat`/`feri`), dan koordinat lat/lon akurat. | OpenStreetMap / Google Maps jarak jalan raya riil & jalur feri resmi ASDP. |

### Prioritas P1 — Tinggi (Menutup Celah Wilayah, Regulasi & Retrieval `0.58`)

| Kode | Jenis Data yang Dibutuhkan | Target Jalur Input | Rincian Atribut / Isi yang Harus Dikumpulkan | Sumber Riset Resmi yang Disarankan |
|---|---|---|---|---|
| **DN-06** | **Data Destinasi, Hotel & Restoran 5 Kabupaten Kurang Terwakili** | `data/toba_operational.db` | Tambah minimal 10–15 destinasi + 5 hotel + 5 restoran untuk masing-masing: **Karo** (Tongging, Sipiso-piso, Gajah Bobok), **Dairi** (Silahisabungan, Taman Wisata Iman), **Pakpak Bharat**, **Humbang Hasundutan** (hotel/kuliner sekitar Sipinsur & Doloksanggul), dan **Tapanuli Utara** (sekitar Silangit, Muara, Tarutung), serta tambahan hotel di **Simalungun** (Parapat). | Dispar masing-masing kabupaten, BPODT (`bpodt.kemenparekraf.go.id`). |
| **DN-07** | **Dokumen FAQ & Ringkasan Kewenangan Regulasi (Solusi Celah S06 & Ambang `0.58`)** | `corpus/` (Markdown/TXT terstruktur → ChromaDB) | Buat dokumen kurasi resmi berisi: (1) Peta kewenangan regulasi (Perpres 89/2024 = rencana induk & proyeksi makro; Perda PDRD = tarif retribusi daerah; Pengelola = tarif operasional); (2) FAQ wisata Danau Toba dalam bahasa sehari-hari (cara ke Toba, tips menginap keluarga, kisaran biaya, etika wisata) untuk menjembatani kueri singkat seperti *"Di mana bisa bermalam?"* dan *"Berapa ongkos masuk?"*. | Disusun tim berbasis verifikasi silang `D01`–`D12` dan dokumen resmi BPODT/Dispar. |
| **DN-08** | **SOP Keselamatan Pelayaran Danau & Kontak Darurat Kawasan** | `corpus/` (PDF/TXT → ChromaDB) | Aturan keselamatan kapal wisata/penumpang (wajib pelampung, batas muatan, larangan berlayar saat angin kencang/ombak tinggi), nomor darurat resmi (Basarnas Danau Toba/Parapat, Polairud, RSUD Porsea, RS HKBP Balige, RSUD Hadrianus Sinaga Pangururan, BPBD Toba/Samosir). | Kemenhub / KSOPP Danau Toba, Basarnas Medan, BPBD Kab. Toba & Samosir, BPODT. |
| **DN-09** | **Perda PDRD, RIPPARDA & Statistik BPS Kabupaten KSPN Lainnya** | `corpus/` (PDF → ChromaDB) | Minimal tambahkan: BPS *Samosir Dalam Angka 2025* (Bab Pariwisata), BPS *Simalungun Dalam Angka 2025* (Bab Pariwisata), serta Perda PDRD/RIPPARDA Simalungun, Taput, Karo, dan Humbahas. | Portal BPS Kabupaten (`samosirkab.bps.go.id`, `simalungunkab.bps.go.id`, dst.) & JDIH daerah. |
| **DN-10** | **Pelengkapan Metadata & Perbaikan OCR Korpus Eksisting** | `corpus/manifest.csv` & `data/corpus/` | (1) Isi 7 URL resmi yang masih `ISI_URL` di `corpus/manifest.csv` (`D04`–`D09`, `D11`); (2) Perbaiki urutan ekstraksi 2-kolom pada `D01` agar teks Pasal 3–8 berurutan bersih; (3) Perbaiki salah baca OCR minor pada `D03` (mis. `TNDUK`). | JDIH Kemenparekraf, BPK RI, `peraturan.go.id`. |

### Prioritas P2 — Pengayaan (Nilai Tambah Demo, Budaya, UMKM & Evaluasi/Fine-Tuning)

| Kode | Jenis Data yang Dibutuhkan | Target Jalur Input | Rincian Atribut / Isi yang Harus Dikumpulkan | Sumber Riset Resmi yang Disarankan |
|---|---|---|---|---|
| **DN-11** | **Direktori Resmi UMKM Pariwisata, Homestay & Sentra Oleh-Oleh** | `data/toba_operational.db` (kolom `umkm_verified` & `produk_unggulan`) | Daftar UMKM binaan resmi (tenun Ulos, kopi Arabika Toba/Lintong/Samosir, kacang Sihobuk, kerajinan gorga, homestay desa wisata bersertifikat) untuk menggantikan heuristik kata kunci `is_umkm` saat ini. | Dinas Koperasi, UKM & Perdagangan Kab. Toba/Samosir, Kemenparekraf (Jadesta / Desa Wisata). |
| **DN-12** | **Kalender Event Tahunan, Panduan Budaya Batak & Musim/Cuaca** | `corpus/` (TXT/MD → ChromaDB) | Jadwal tahunan agenda resmi (Festival Danau Toba, Aquabike/F1H2O, Pesta Budaya/Horja, Sigale-gale), profil iklim/musim hujan vs kemarau Danau Toba, serta etiket berkunjung ke situs sejarah/adat Batak (Makam Raja Sidabutar, Batu Parsidangan, Pusuk Buhit). | BPODT, Kemenparekraf *Karisma Event Nusantara (KEN)*, BMKG Stasiun Meteorologi Silangit. |
| **DN-13** | **Standar CHSE Daya Tarik Wisata (DTW) & Homestay/Pondok Wisata Terbaru** | `corpus/` (PDF → ChromaDB) | Melengkapi `D06`/`D07` (edisi 2020 Covid) dengan pedoman CHSE DTW & standar homestay/desa wisata terbaru pasca-pandemi. | Kemenparekraf / JDIH Pariwisata. |
| **DN-14** | **Dataset Pasangan Q&A untuk *Fine-Tuning* / *Prompt-Tuning* & Perluasan *Golden Set*** | `data/eval/` atau `analysis/` (JSONL) | Minimal 50–100 pasangan Q&A mencakup: (a) kueri bahasa sehari-hari/slang wisatawan Indonesia & Inggris; (b) kueri multi-intent (paket + rute + kuliner halal + feri); (c) kueri jebakan & penolakan aman; lengkap dengan anotasi `expected_tools`, `expected_citations`, dan `reference_answer`. | Dikurasi internal oleh Kelompok 7 berdasarkan daftar skenario Bagian 3 di atas. |

---

## 5. Templat Format Input Data untuk Tim Riset

Agar data hasil riset bisa langsung masuk ke pipeline proyek tanpa kerja ulang, gunakan format berikut:

### 5.1 Templat Penambahan Data Operasional (CSV/JSONL untuk `toba_operational.db`)
Simpan hasil riset tempat/transportasi/kuliner dengan kolom standar:
```csv
title,record_type,kabupaten,address,lat,lon,entry_fee_raw,harga_min,harga_max,is_gratis,operational_hour,status,rating,fasilitas,halal_status,is_umkm_verified,umkm_source,description,source_url,verified_date
```
**Aturan Kualitas Wajib (Selaras UU PDP No. 27/2022 & Kontrak M4):**
- **Jangan** masukkan nomor HP pribadi, nama pengulas, akun media sosial pribadi, atau teks ulasan mentah pengguna (hanya kontak resmi instansi/bisnis publik).
- **Jangan** isi `0` jika harga tidak ditemukan — biarkan kosong (`NULL`). Nilai `0` dan `is_gratis=1` hanya untuk tempat yang terkonfirmasi gratis.
- Sertakan `source_url` dan `verified_date` (`YYYY-MM-DD`) pada setiap baris agar transparansi *snapshot* terjaga.

### 5.2 Templat Penambahan Dokumen Korpus (`corpus/manifest.csv`)
Setiap dokumen PDF/TXT/MD baru wajib dicatat pada `corpus/manifest.csv` dengan kolom lengkap:
```csv
doc_id,nama_file,judul,jenis,penerbit,tahun,status,bahasa,kategori,url_sumber,tanggal_akses,catatan
```
Gunakan kategori terstandar yang dikenali `agent_core.py`: `tarif_retribusi`, `rencana_induk`, `standar_layanan`, `keselamatan_wisata`, `dasar_hukum`, `statistik` (atau tambahkan kategori baru `transportasi_feri` / `budaya_event` secara serentak di `manifest.csv` dan `agent_core.py` saat tahap integrasi nanti).

### 5.3 Templat Penambahan Simpul & Sisi Graf Rute (`search.py`)
```csv
node_id,nama_tampil,kabupaten,lat,lon,tipe_simpul
```
```csv
from_node,to_node,jarak_km,estimasi_menit,moda,catatan_sumber
```

### 5.4 Templat Dataset Q&A (*Fine-Tuning* / Perluasan *Golden Set*)
```json
{
  "id": "QA-001",
  "persona": "wisatawan",
  "bahasa": "id",
  "pertanyaan": "Berapa tarif feri Ajibata ke Ambarita untuk 1 mobil pribadi dan 4 penumpang?",
  "expected_tools": ["cari_katalog_wisata"],
  "expected_evidence_type": "mcp_transport_or_rag_asdp",
  "reference_answer": "Jawaban singkat berbasis bukti resmi beserta batas snapshot/sumber."
}
```

---

## 6. Rekomendasi Pembagian Riset Tim (Kelompok 7)

| Anggota | Fokus Riset Data yang Disarankan | Deliverable Riset |
|---|---|---|
| **Ventyola Rohati Napitupulu (`12S24042`)** | **DN-01, DN-07, DN-08, DN-09, DN-10, DN-13** (Regulasi PDRD terbaru, SOP pelayaran & kontak darurat, BPS/RIPPARDA 6 kabupaten lain, pelengkapan `ISI_URL`, FAQ regulasi). | Paket dokumen PDF/TXT bersih + pembaruan rancangan `manifest.csv`. |
| **Grasia Simanullang (`12S24027`)** | **DN-02, DN-03, DN-04, DN-06, DN-11** (Tarif & jadwal feri/transportasi, pelengkapan kolom `NULL` 404 record, label halal/non-halal, data Karo/Dairi/Pakpak Bharat/Humbahas/Taput, direktori UMKM). | Spreadsheet terstruktur siap konversi ke `hackathon_tourism_clean.jsonl` / SQLite. |
| **Michael Pratama Nasution (`12S24003`)** | **DN-05, DN-12, DN-14** (Perluasan graf rute 20–25 simpul + waktu tempuh & moda, kalender event/budaya/cuaca, serta kurasi 50–100 pasangan Q&A untuk *fine-tuning* / perluasan *Golden Set*). | Tabel simpul/sisi graf M1 + dataset `qa_dataset.jsonl` teranotasi. |
