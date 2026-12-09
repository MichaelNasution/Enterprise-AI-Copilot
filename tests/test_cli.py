"""Deterministic offline tests for Milestone 4 CLI (`chat.py`)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from google.genai import types

import chat
from agent_core import AgentResponse, ReActStep
from mcp_server import mcp
from src.citation_guard import CitationAuditResult, EvidenceRecord
from src.mcp_client import TobaMCPClient


def _fake_fc_response(
    calls: list[tuple[str, dict[str, Any]]],
    *,
    model_version: str = "gemini-3.5-flash-lite",
) -> types.GenerateContentResponse:
    """Build a synthetic Gemini GenerateContentResponse with function_call parts."""
    parts = [types.Part.from_function_call(name=name, args=args) for name, args in calls]
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))],
        model_version=model_version,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=40,
            candidates_token_count=15,
            total_token_count=55,
        ),
    )


def _fake_text_response(
    text: str,
    *,
    model_version: str = "gemini-3.5-flash-lite",
) -> types.GenerateContentResponse:
    """Build a synthetic Gemini GenerateContentResponse with final answer text."""
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
            )
        ],
        model_version=model_version,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=60,
            candidates_token_count=30,
            total_token_count=90,
        ),
    )


class _FakeModelsNamespace:
    def __init__(self, script: list[types.GenerateContentResponse]) -> None:
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> types.GenerateContentResponse:
        self.calls.append(kwargs)
        if not self._script:
            raise RuntimeError("No scripted fake Gemini responses remaining.")
        return self._script.pop(0)


class _FakeGenAIClient:
    def __init__(self, script: list[types.GenerateContentResponse]) -> None:
        self.models = _FakeModelsNamespace(script)


def test_cli_arg_parser_defaults_and_flags() -> None:
    """Verify default CLI options and overrides parse cleanly."""
    parser = chat.build_arg_parser()

    defaults = parser.parse_args([])
    assert defaults.trace is True
    assert defaults.rag_only is False
    assert defaults.once is None
    assert defaults.model is None
    assert defaults.max_steps is None
    assert defaults.db is None

    custom = parser.parse_args(
        [
            "--no-trace",
            "--rag-only",
            "--once",
            "Apa objek retribusi?",
            "--model",
            "gemini-3.5-flash-lite",
            "--max-steps",
            "4",
            "--db",
            "custom_ops.db",
        ]
    )
    assert custom.trace is False
    assert custom.rag_only is True
    assert custom.once == "Apa objek retribusi?"
    assert custom.model == "gemini-3.5-flash-lite"
    assert custom.max_steps == 4
    assert custom.db == Path("custom_ops.db")


def test_format_agent_response_toggles_trace_panel() -> None:
    """Ensure Thought Trace toggles cleanly and phantom citation warnings are visible."""
    ev = EvidenceRecord(
        citation_id="D01-c044",
        source_kind="rag",
        label="D01 · retribusi",
        excerpt="Objek retribusi meliputi tempat rekreasi dan sarana olah raga.",
        metadata={"doc_id": "D01"},
    )
    audit = CitationAuditResult(
        cleaned_answer="Objek retribusi mencakup tempat rekreasi [D01-c044].",
        raw_citations_found=["D01-c044", "D99-c999"],
        verified_citations=[ev],
        phantom_citations=["D99-c999"],
        has_phantom_citations=True,
        citation_precision=0.5,
        warnings=["Sitasi palsu 'D99-c999' dihapus dari jawaban akhir."],
    )
    response = AgentResponse(
        question="Apa objek retribusi?",
        answer=audit.cleaned_answer,
        status="COMPLETED",
        steps=[
            ReActStep(
                step_index=1,
                thought="Mencari bukti regulasi Perda.",
                action="cari_dokumen_pengetahuan",
                action_input={"kueri": "tarif retribusi", "tipe_sumber": "dokumen"},
                observation="Ditemukan D01-c044.",
                is_error=False,
                duration_ms=42.5,
            )
        ],
        citations=[ev],
        citation_audit=audit,
        telemetry_spans=[],
        telemetry_summary={
            "total_spans": 2,
            "error_count": 0,
            "total_duration_ms": 123.4,
            "tokens": {"prompt_tokens": 100, "output_tokens": 50, "total_tokens": 150},
        },
        requested_model="gemini-2.5-flash",
        actual_model_version="gemini-3.5-flash-lite",
        trace_id="trace-test-01",
    )

    with_trace = chat.format_agent_response(response, show_trace=True)
    assert "=== Jawaban ===" in with_trace
    assert "=== Sitasi Terverifikasi ===" in with_trace
    assert "[D01-c044]" in with_trace
    assert "[Peringatan Audit Sitasi]" in with_trace
    assert "D99-c999" in with_trace
    assert "=== Thought Trace ===" in with_trace
    assert "cari_dokumen_pengetahuan" in with_trace
    assert "=== Ringkasan Eksekusi ===" in with_trace
    assert "gemini-3.5-flash-lite" in with_trace
    assert "total=150" in with_trace

    without_trace = chat.format_agent_response(response, show_trace=False)
    assert "=== Jawaban ===" in without_trace
    assert "=== Sitasi Terverifikasi ===" in without_trace
    assert "=== Ringkasan Eksekusi ===" in without_trace
    assert "=== Thought Trace ===" not in without_trace


def test_rag_only_mode_handles_in_domain_and_ood(monkeypatch, capsys) -> None:
    """Verify `--rag-only --once` retrieves Perda citations in-domain and blocks OOD queries."""
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")

    rc_in = chat.main(
        ["--rag-only", "--once", "tarif retribusi tempat rekreasi dan sarana olah raga"]
    )
    out_in = capsys.readouterr().out
    assert rc_in == 0
    assert "D01" in out_in

    rc_ood = chat.main(["--rag-only", "--once", "Cara membuat pasta karbonara"])
    out_ood = capsys.readouterr().out
    assert rc_ood == 0
    assert "[Ditolak Guardrail]" in out_ood


def test_run_agent_once_with_fake_client_and_mcp(monkeypatch) -> None:
    """Run hybrid RAG + FastMCP `run_agent_once` offline via FakeGenAIClient & in-memory MCP."""
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")

    fake_client = _FakeGenAIClient(
        script=[
            _fake_fc_response(
                [
                    (
                        "cari_dokumen_pengetahuan",
                        {
                            "kueri": "tarif retribusi tempat rekreasi dan sarana olah raga",
                            "tipe_sumber": "dokumen",
                        },
                    )
                ]
            ),
            _fake_fc_response(
                [("cek_detail_lokasi", {"nama_atau_id": "Pantai Pasir Putih Lumban Bul-bul Balige"})]
            ),
            _fake_text_response(
                "Objek retribusi mencakup pelayanan tempat rekreasi dan sarana olah raga "
                "[D01-c044], sementara Pantai Pasir Putih Lumban Bul-bul Balige tercatat "
                "berkisaran Rp5.000 - Rp10.000 [9730123eaff5fd42d751]."
            ),
        ]
    )

    async def _exercise() -> tuple[AgentResponse, str]:
        async with TobaMCPClient(in_memory_server=mcp) as mcp_client:
            return await chat.run_agent_once(
                "Apa objek retribusi Perda 12/2012 dan kisaran tiket Pantai Lumban Bul-bul?",
                genai_client=fake_client,
                mcp_client=mcp_client,
                model_name="gemini-3.5-flash-lite",
                show_trace=True,
            )

    response, formatted = asyncio.run(_exercise())
    assert response.status == "COMPLETED"
    cited_ids = {rec.citation_id for rec in response.citations}
    assert "D01-c044" in cited_ids
    assert "MCP:cek_detail_lokasi | 9730123eaff5fd42d751" in cited_ids
    assert "=== Thought Trace ===" in formatted
    assert "cari_dokumen_pengetahuan" in formatted
    assert "cek_detail_lokasi" in formatted
    assert "gemini-3.5-flash-lite" in formatted


def test_cli_missing_api_key_returns_actionable_error(monkeypatch, capsys) -> None:
    """Ensure missing Gemini credentials fail early with clear remediation guidance."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("chat.load_dotenv", lambda *args, **kwargs: False)

    rc = chat.main(["--once", "Halo Toba"])
    captured = capsys.readouterr()
    combined = captured.out + captured.err

    assert rc == 1
    assert "GEMINI_API_KEY" in combined
    assert ".env.example" in combined
    assert "--rag-only" in combined

    rc_empty = chat.main(["--once", "   "])
    assert rc_empty == 1


def test_cli_rejects_directory_as_operational_database(tmp_path):
    errors, resolved = chat._check_agent_prerequisites(tmp_path, require_api_key=False)
    assert resolved == tmp_path
    assert any("SQLite" in message for message in errors)
