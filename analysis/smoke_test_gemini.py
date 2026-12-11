"""Smoke test konektivitas SDK google-genai untuk baseline Fase 0 Milestone 4."""

from __future__ import annotations

import importlib.metadata
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types


DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"
T04_TARGET_MODEL = "gemini-2.5-flash"
OUTPUT_PATH = Path(__file__).resolve().parent / "gemini_smoke_test.json"


def _sanitize_message(message: str, secret: str) -> str:
    """Pastikan nilai kunci API tidak pernah muncul dalam log atau laporan galat."""
    if secret and secret in message:
        return message.replace(secret, "[REDACTED_API_KEY]")
    return message


def _extract_usage(resp: Any) -> dict[str, int | None] | None:
    """Ambil ringkasan token pemakaian dari respons SDK bila tersedia."""
    usage = getattr(resp, "usage_metadata", None)
    if usage is None:
        return None
    return {
        "prompt_token_count": getattr(usage, "prompt_token_count", None),
        "candidates_token_count": getattr(usage, "candidates_token_count", None),
        "total_token_count": getattr(usage, "total_token_count", None),
    }


def _probe_model(client: genai.Client, model_id: str, secret: str) -> dict[str, Any]:
    """Jalankan satu permintaan uji ke model Gemini dan ukur latensi serta statusnya."""
    t0 = time.perf_counter()
    try:
        resp = client.models.generate_content(
            model=model_id,
            contents="Balas tepat dengan satu kata: SIAP",
            config=types.GenerateContentConfig(
                system_instruction="Anda asisten uji konektivitas. Patuhi format jawaban secara persis.",
                temperature=0.0,
                max_output_tokens=32,
            ),
        )
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "requested_model": model_id,
            "status": "ok",
            "latency_ms": latency_ms,
            "response_text": (getattr(resp, "text", None) or "").strip(),
            "actual_model_version": getattr(resp, "model_version", None),
            "usage_metadata": _extract_usage(resp),
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "requested_model": model_id,
            "status": "error",
            "latency_ms": latency_ms,
            "error_type": type(exc).__name__,
            "error_message": _sanitize_message(str(exc), secret),
        }


def run_smoke_test() -> dict[str, Any]:
    """Eksekusi smoke test pada model T04 dan model terkonfigurasi lalu simpan JSON."""
    load_dotenv()

    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if google_key:
        api_key = google_key
        api_key_source = "GOOGLE_API_KEY"
    elif gemini_key:
        api_key = gemini_key
        api_key_source = "GEMINI_API_KEY"
    else:
        raise RuntimeError(
            "Kunci API tidak ditemukan. Atur GOOGLE_API_KEY atau GEMINI_API_KEY di .env atau lingkungan."
        )

    configured_model = os.environ.get("GEMINI_MODEL", DEFAULT_FALLBACK_MODEL).strip() or DEFAULT_FALLBACK_MODEL
    models_to_probe = list(dict.fromkeys([T04_TARGET_MODEL, configured_model]))

    client = genai.Client(api_key=api_key)
    probes = [_probe_model(client, model_id, api_key) for model_id in models_to_probe]

    report = {
        "tested_at_utc": datetime.now(timezone.utc).isoformat(),
        "sdk_package": "google-genai",
        "sdk_version": importlib.metadata.version("google-genai"),
        "api_key_source": api_key_source,
        "configured_env_model": configured_model,
        "probes": probes,
    }

    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Smoke test SDK google-genai {report['sdk_version']} selesai (sumber kunci: {api_key_source}).")
    for probe in probes:
        if probe["status"] == "ok":
            print(
                f"  [OK] {probe['requested_model']} -> text={probe['response_text']!r} "
                f"| actual_version={probe['actual_model_version']} | {probe['latency_ms']} ms"
            )
        else:
            print(
                f"  [ERR] {probe['requested_model']} -> {probe['error_type']} "
                f"| {probe['latency_ms']} ms"
            )
    print(f"Laporan tersimpan di: {OUTPUT_PATH}")
    return report


if __name__ == "__main__":
    run_smoke_test()
