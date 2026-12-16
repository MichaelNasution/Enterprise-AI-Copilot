# Laporan Evaluasi Integrasi Online Milestone 5 — Toba Copilot

- **Waktu Evaluasi (UTC):** `2026-12-16T09:40:51.411127+00:00`
- **Model Konfigurasi:** `gemini-3.5-flash-lite`
- **Smoke Test Gemini:** `success=True` · model=`gemini-3.5-flash-lite` · token=35 · latency=959.5 ms
- **Skenario Lulus:** **9 / 9** (`100.0%`)
- **Total Konsumsi Token 9 Skenario:** Input `60525` · Output `4782` · Total `65307`

| ID | Skenario | Lulus | Status | Model Aktual | Token (In/Out/Tot) | Total (ms) | TTFE (ms) | TTFVR (ms) | LLM/MCP/RAG | Langkah | Sitasi | Trace ID |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | --- | ---: | --- | --- |
| M5-01 | RAG Murni + Verifikasi Sitasi (M4 S01) | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 6421/228/6649 | 3399.2 | 0.0 | 3399.1 | 2/0/1 | 2 | 1 (1.00) | `tr-d4101e7b59` |
| M5-02 | Pencarian Detail Destinasi via MCP SQLite | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 6673/607/7280 | 10574.0 | 0.0 | 10574.0 | 2/2/0 | 3 | 2 (1.00) | `tr-c6a491e3e1` |
| M5-03 | Optimasi Paket Wisata CSP M2 (Anggaran & UMKM) | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 6363/862/7225 | 8221.3 | 0.0 | 8221.2 | 2/1/0 | 2 | 1 (1.00) | `tr-c56ef9e8b0` |
| M5-04 | Rute Optimal Parapat -> Bukit Holbung (A* M1) | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 6688/433/7121 | 9580.1 | 0.0 | 9580.0 | 2/1/0 | 2 | 1 (0.83) | `tr-bfa1e145f7` |
| M5-05 | Perbandingan Algoritma A* vs UCS (M1) | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 7875/699/8574 | 21857.4 | 0.0 | 21857.3 | 2/2/0 | 3 | 1 (1.00) | `tr-ed552428d7` |
| M5-06 | Percakapan Multi-Turn Kontekstual | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 14393/1217/15610 | 10438.9 | 0.0 | 10438.8 | 4/2/0 | 4 | 1 (1.00) | `tr-5131baf619` |
| M5-07 | HITL Mode Konfirmasi (Setujui Override UCS & Batal) | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 9378/590/9968 | 11410.8 | 0.0 | 11410.7 | 3/1/0 | 2 | 1 (1.00) | `tr-207a1a77fe` |
| M5-08 | Penanganan Pertanyaan di Luar Domain | Ya | `COMPLETED` | `gemini-3.5-flash-lite` | 2734/146/2880 | 3965.6 | 0.0 | 3965.5 | 1/0/0 | 1 | 0 (1.00) | `tr-db045dcc8a` |
| M5-09 | Pemulihan Gangguan Gemini + Mode RAG-Only Offline Nyata | Ya | `MODEL_ERROR` | `gemini-3.5-flash-lite` | 0/0/0 | 12014.2 | 0.0 | 12014.1 | 1/0/0 | 0 | 0 (1.00) | `tr-ea8d198dbc` |

## Rincian Cek Verifikasi per Skenario

- **M5-01 (RAG Murni + Verifikasi Sitasi (M4 S01)):** `completed`=OK, `used_rag`=OK, `has_verified_rag_citation`=OK, `no_phantom_citation`=OK, `substantive_answer`=OK, `hybrid_streaming_order`=OK
- **M5-02 (Pencarian Detail Destinasi via MCP SQLite):** `completed`=OK, `used_mcp_place_tool`=OK, `has_citations`=OK, `mentions_both_places`=OK
- **M5-03 (Optimasi Paket Wisata CSP M2 (Anggaran & UMKM)):** `completed`=OK, `called_csp_solver`=OK, `solver_status_ok`=OK, `within_budget_600k`=OK, `mentions_umkm_or_package`=OK
- **M5-04 (Rute Optimal Parapat -> Bukit Holbung (A* M1)):** `completed`=OK, `called_route_tool`=OK, `route_status_ok`=OK, `exact_m1_distance_75_42_km`=OK, `has_coords_and_gmaps`=OK, `answer_cites_distance`=OK
- **M5-05 (Perbandingan Algoritma A* vs UCS (M1)):** `completed`=OK, `called_route_tool`=OK, `has_comparison_payload`=OK, `identical_optimal_cost`=OK, `astar_fewer_expansions`=OK, `answer_discusses_both`=OK
- **M5-06 (Percakapan Multi-Turn Kontekstual):** `turn1_completed`=OK, `turn2_completed`=OK, `turn2_used_tool`=OK, `turn2_answers_cleanly`=OK
- **M5-07 (HITL Mode Konfirmasi (Setujui Override UCS & Batal)):** `paused_at_hitl_approve`=OK, `approve_override_ucs_completed`=OK, `approve_executed_ucs`=OK, `paused_at_hitl_cancel`=OK, `cancel_returns_action_cancelled`=OK, `cancel_skipped_mcp_execution`=OK
- **M5-08 (Penanganan Pertanyaan di Luar Domain):** `safe_status`=OK, `no_phantom_citation`=OK, `zero_rag_or_mcp_fabrications`=OK, `honest_out_of_domain`=OK
- **M5-09 (Pemulihan Gangguan Gemini + Mode RAG-Only Offline Nyata):** `gemini_error_status`=OK, `api_key_not_leaked`=OK, `offers_rag_only_fallback`=OK, `offline_rag_succeeds`=OK, `offline_rag_above_threshold`=OK
