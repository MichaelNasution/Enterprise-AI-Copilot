"""Utilitas telemetri JSON terstruktur, persentil latensi, dan estimasi token (Fase 4)."""

from __future__ import annotations

import json
import logging
import math
import time
from contextlib import contextmanager
from typing import Any, Iterator


logger = logging.getLogger("toba.telemetry")


@contextmanager
def trace_span(
    name: str,
    trace_id: str,
    sink: list[dict[str, Any]],
    **attrs: Any,
) -> Iterator[dict[str, Any]]:
    """Ukur durasi dan status galat satu langkah eksekusi ke sink log JSON."""
    t0 = time.perf_counter()
    rec: dict[str, Any] = {
        "trace_id": trace_id,
        "span": name,
        **attrs,
        "error": False,
    }
    try:
        yield rec
    except Exception as exc:
        rec["error"] = True
        rec["error_type"] = type(exc).__name__
        rec["error_message"] = "Terjadi galat saat menjalankan langkah."
        raise
    finally:
        rec["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        sink.append(rec)
        logger.info(json.dumps(rec, ensure_ascii=False))


def calculate_percentile(values: list[float], p: float) -> float:
    """Hitung persentil ke-p menggunakan metode peringkat terdekat (Slide W14 hlm. 18)."""
    if not values:
        return 0.0
    if p <= 0:
        return float(min(values))
    if p >= 100:
        return float(max(values))
    ordered = sorted(float(v) for v in values)
    rank = math.ceil((p / 100.0) * len(ordered))
    index = max(0, min(len(ordered) - 1, rank - 1))
    return round(ordered[index], 2)


def estimate_quadratic_tokens(
    num_turns: int,
    base_tokens: int,
    delta_per_turn: int,
) -> int:
    """Hitung biaya token kumulatif loop ReAct T(n) = n*B + d*n*(n-1)/2 (Slide W11 hlm. 13)."""
    if num_turns <= 0:
        return 0
    return num_turns * base_tokens + delta_per_turn * (num_turns * (num_turns - 1) // 2)


def summarize_spans(spans: list[dict[str, Any]]) -> dict[str, Any]:
    """Ringkas total durasi, error, persentil p50/p95 per komponen, serta pemakaian token."""
    grouped: dict[str, list[float]] = {}
    error_count = 0
    total_duration_ms = 0.0
    prompt_tokens = 0
    output_tokens = 0
    total_tokens = 0

    for span in spans:
        span_name = str(span.get("span") or "unknown")
        dur = float(span.get("duration_ms") or 0.0)
        grouped.setdefault(span_name, []).append(dur)
        total_duration_ms += dur
        if span.get("error"):
            error_count += 1
        if span_name == "llm_call":
            prompt_tokens += int(span.get("prompt_tokens") or 0)
            output_tokens += int(span.get("output_tokens") or 0)
            total_tokens += int(span.get("total_tokens") or 0)

    by_span = {
        name: {
            "count": len(durs),
            "p50_ms": calculate_percentile(durs, 50.0),
            "p95_ms": calculate_percentile(durs, 95.0),
            "total_ms": round(sum(durs), 2),
        }
        for name, durs in grouped.items()
    }

    return {
        "total_spans": len(spans),
        "error_count": error_count,
        "total_duration_ms": round(total_duration_ms, 2),
        "by_span": by_span,
        "tokens": {
            "prompt_tokens": prompt_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
        },
    }
