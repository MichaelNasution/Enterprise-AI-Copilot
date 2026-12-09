"""Interactive and single-shot CLI for Toba Copilot (Milestone 4 ReAct Agent + M3 RAG mode)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Ensure repository root is importable when running `python chat.py`.
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent_core import AgentResponse, TobaReActAgent
from src.build_operational_db import DEFAULT_DB_PATH
from src.mcp_client import TobaMCPClient
from src.retriever import get_default_retriever

MAX_HISTORY_MESSAGES = 12  # Last 6 user-assistant turns.


def _configure_console_encoding() -> None:
    """Safely switch standard streams to UTF-8 on non-UTF-8 Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower()
        if encoding != "utf-8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for Toba Copilot."""
    parser = argparse.ArgumentParser(
        description="Toba Copilot — CLI Agen Cerdas ReAct + RAG + FastMCP (Milestone 4)"
    )
    parser.add_argument(
        "--trace",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Tampilkan Thought Trace langkah ReAct pada output (gunakan --no-trace untuk menyembunyikan).",
    )
    parser.add_argument(
        "--rag-only",
        action="store_true",
        help="Jalankan mode pencarian basis pengetahuan Milestone 3 tanpa LLM dan tanpa MCP.",
    )
    parser.add_argument(
        "--once",
        type=str,
        default=None,
        help="Ajukan satu pertanyaan secara non-interaktif lalu keluar.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Override nama model Gemini (default mengikuti GEMINI_MODEL di .env).",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="Override batas maksimum putaran ReAct loop.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path ke berkas SQLite operasional (default: data/toba_operational.db).",
    )
    return parser


def resolve_operational_db_path(db_path: Path | None = None) -> Path:
    """Resolve the operational SQLite database path from CLI flag, env var, or default."""
    if db_path is not None:
        return Path(db_path)
    env_db = os.environ.get("TOBA_OPERATIONAL_DB", "").strip()
    if env_db:
        return Path(env_db)
    return DEFAULT_DB_PATH


def _check_agent_prerequisites(
    db_path: Path | None = None,
    *,
    require_api_key: bool = True,
    require_db: bool = True,
) -> tuple[list[str], Path]:
    """Validate `.env` API key and operational SQLite DB before starting the ReAct agent."""
    load_dotenv()
    resolved_db = resolve_operational_db_path(db_path)
    errors: list[str] = []

    if require_api_key:
        api_key = (
            os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY") or ""
        ).strip()
        if not api_key:
            errors.append(
                "API key Gemini belum ditemukan (GOOGLE_API_KEY / GEMINI_API_KEY). "
                "Salin .env.example menjadi .env lalu isi GEMINI_API_KEY, atau jalankan "
                "`uv run python chat.py --rag-only` untuk mode pencarian basis pengetahuan offline."
            )

    if require_db and not resolved_db.is_file():
        errors.append(
            f"Basis data operasional SQLite tidak ditemukan di '{resolved_db}'. "
            "Jalankan `uv run python -m src.build_operational_db` terlebih dahulu, arahkan `--db`, "
            "atau gunakan `--rag-only` untuk mode pencarian dokumen saja."
        )

    return errors, resolved_db


def _truncate_text(text: str, max_chars: int = 220) -> str:
    """Collapse newlines and truncate long text snippets for clean CLI display."""
    compact = " ".join(str(text).split())
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def format_rag_only_result(res: dict[str, Any]) -> str:
    """Format Milestone 3 `search_with_guardrail` output into readable CLI text."""
    lines: list[str] = []
    if res.get("status") == "rejected":
        lines.append(f"[Ditolak Guardrail] {res.get('message', 'Kueri ditolak guardrail.')}")
        lines.append(
            "Saran: Coba ajukan pertanyaan seputar wisata, aturan, retribusi, atau akomodasi di Danau Toba."
        )
        return "\n".join(lines)

    docs = res.get("results", [])
    similarity = float(res.get("similarity", 0.0))
    filtered_out = int(res.get("filtered_out_count", 0))
    header = f"Ditemukan {len(docs)} dokumen relevan (Top Similarity: {similarity:.4f})"
    if filtered_out > 0:
        header += f" | Tersaring ambang: {filtered_out}"
    lines.append(header)
    lines.append("")

    for idx, doc in enumerate(docs, 1):
        meta = doc.get("metadata", {}) or {}
        src = meta.get("doc_id", meta.get("source_type", "dokumen"))
        kat = meta.get("kategori", "-")
        chunk_id = doc.get("id") or meta.get("chunk_id") or "-"
        text_body = doc.get("dokumen") or doc.get("document") or ""
        lines.append(
            f"  [{idx}] Skor: {float(doc.get('similarity', 0.0)):.4f} | Sumber: {src} ({chunk_id}) | Kategori: {kat}"
        )
        lines.append(f'      "{_truncate_text(text_body, 220)}"')

    return "\n".join(lines)


def format_agent_response(response: AgentResponse, *, show_trace: bool = True) -> str:
    """Format an `AgentResponse` into Jawaban, Sitasi Terverifikasi, optional Thought Trace, and Summary."""
    lines: list[str] = []

    lines.append("=== Jawaban ===")
    lines.append(response.answer.strip() if response.answer else "(Tidak ada jawaban)")

    lines.append("")
    lines.append("=== Sitasi Terverifikasi ===")
    if response.citations:
        for record in response.citations:
            lines.append(f"- [{record.citation_id}] ({record.source_kind}) {record.label}")
    else:
        lines.append("- (Tidak ada ID bukti eksternal yang terpakai)")

    audit = response.citation_audit
    if audit.has_phantom_citations or audit.warnings:
        phantom_note = ", ".join(audit.phantom_citations) if audit.phantom_citations else "-"
        lines.append(
            f"[Peringatan Audit Sitasi] ID tidak terverifikasi dihapus: {phantom_note} "
            f"(presisi sitasi: {audit.citation_precision:.2f})"
        )
        for warning in audit.warnings:
            lines.append(f"  * {warning}")

    if show_trace:
        lines.append("")
        lines.append("=== Thought Trace ===")
        if response.steps:
            for step in response.steps:
                state_label = "ERROR" if step.is_error else "OK"
                lines.append(
                    f"[Langkah {step.step_index}] Aksi: {step.action} | "
                    f"Durasi: {step.duration_ms:.1f} ms | Status: {state_label}"
                )
                if step.thought:
                    lines.append(f"  Thought  : {_truncate_text(step.thought, 200)}")
                args_json = json.dumps(step.action_input or {}, ensure_ascii=False, sort_keys=True)
                lines.append(f"  Argumen  : {_truncate_text(args_json, 200)}")
                lines.append(f"  Observasi: {_truncate_text(step.observation, 240)}")
        else:
            lines.append("- (Tidak ada pemanggilan alat / dihentikan oleh guardrail sebelum loop ReAct)")

    summary = response.telemetry_summary or {}
    tokens = summary.get("tokens", {}) or {}
    total_ms = float(summary.get("total_duration_ms", 0.0))
    err_count = int(summary.get("error_count", 0))
    actual_ver = response.actual_model_version or "-"

    lines.append("")
    lines.append("=== Ringkasan Eksekusi ===")
    lines.append(
        f"Status: {response.status} | Model Diminta: {response.requested_model} | "
        f"Versi Aktual: {actual_ver} | Trace ID: {response.trace_id}"
    )
    lines.append(
        f"Latensi Total: {total_ms:.1f} ms | Span Error: {err_count} | "
        f"Token: total={tokens.get('total_tokens', 0)} "
        f"(prompt={tokens.get('prompt_tokens', 0)}, output={tokens.get('output_tokens', 0)})"
    )

    return "\n".join(lines)


async def run_agent_once(
    question: str,
    *,
    history: list[tuple[str, str]] | None = None,
    genai_client: Any | None = None,
    retriever: Any | None = None,
    mcp_client: TobaMCPClient | None = None,
    model_name: str | None = None,
    max_steps: int | None = None,
    db_path: Path | None = None,
    show_trace: bool = True,
) -> tuple[AgentResponse, str]:
    """Run a single turn of `TobaReActAgent` (reusing an active MCP client if provided)."""
    active_retriever = retriever or get_default_retriever()

    async def _run_with_client(active_mcp: TobaMCPClient) -> AgentResponse:
        agent = TobaReActAgent(
            genai_client=genai_client,
            model_name=model_name,
            retriever=active_retriever,
            mcp_client=active_mcp,
            max_steps=max_steps,
        )
        return await agent.arun(question, history=history)

    if mcp_client is not None:
        response = await _run_with_client(mcp_client)
    else:
        resolved_db = resolve_operational_db_path(db_path)
        async with TobaMCPClient(db_path=resolved_db) as managed_mcp:
            response = await _run_with_client(managed_mcp)

    return response, format_agent_response(response, show_trace=show_trace)


def run_rag_only_once(
    question: str,
    *,
    retriever: Any | None = None,
    top_k: int = 3,
) -> tuple[dict[str, Any], str]:
    """Run one offline Milestone 3 semantic retrieval query without calling LLM or MCP."""
    active_retriever = retriever or get_default_retriever()
    result = active_retriever.search_with_guardrail(query=question, top_k=top_k)
    return result, format_rag_only_result(result)


def run_rag_only_interactive(*, retriever: Any | None = None) -> int:
    """Run the Milestone 3 interactive knowledge-base retrieval loop."""
    print("=" * 68)
    print("TOBA COPILOT — MODE RAG-ONLY (MILESTONE 3)")
    print("Mencakup 12 Regulasi/SOP Resmi & 404 Fakta Destinasi Danau Toba")
    print("Ketik pertanyaan Anda, atau ketik 'q' / 'exit' untuk keluar.")
    print("=" * 68)

    print("\nMemuat modul retriever & basis data ChromaDB...")
    active_retriever = retriever or get_default_retriever()
    print("Siap! Silakan mulai bertanya.\n")

    while True:
        try:
            query = input("Tanya Toba Copilot [RAG-Only] > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nSampai jumpa!")
            break

        if not query:
            continue
        if query.lower() in {"q", "quit", "exit"}:
            print("Terima kasih! Sampai jumpa.")
            break

        _, formatted = run_rag_only_once(query, retriever=active_retriever, top_k=3)
        print(f"\n{formatted}\n")

    return 0


async def run_interactive_agent(
    args: argparse.Namespace,
    *,
    genai_client: Any | None = None,
    retriever: Any | None = None,
    mcp_client: TobaMCPClient | None = None,
) -> int:
    """Run the interactive Milestone 4 ReAct Agent CLI with persistent FastMCP connection."""
    errors, resolved_db = _check_agent_prerequisites(
        args.db,
        require_api_key=(genai_client is None),
        require_db=(mcp_client is None),
    )
    if errors:
        for err in errors:
            print(f"[Error Prasyarat] {err}", file=sys.stderr)
        return 1

    print("=" * 68)
    print("TOBA COPILOT — AGEN CERDAS REACT + RAG + FASTMCP (MILESTONE 4)")
    print("Perintah sesi: /trace (toggle Thought Trace), /reset (hapus riwayat), q/exit (keluar)")
    print("=" * 68)

    print("\nMemuat retriever ChromaDB & menghubungkan server FastMCP stdio...")
    active_retriever = retriever or get_default_retriever()

    async def _repl(active_mcp: TobaMCPClient) -> int:
        history: list[tuple[str, str]] = []
        show_trace = bool(args.trace)
        print(
            f"Siap! Mode Thought Trace: {'AKTIF' if show_trace else 'NONAKTIF'}.\n"
        )
        while True:
            try:
                query = input("Tanya Toba Copilot > ").strip()
            except (KeyboardInterrupt, EOFError):
                print("\nSampai jumpa!")
                break

            if not query:
                continue
            lowered = query.lower()
            if lowered in {"q", "quit", "exit"}:
                print("Terima kasih! Sampai jumpa.")
                break
            if lowered == "/reset":
                history.clear()
                print("Riwayat percakapan berhasil direset.\n")
                continue
            if lowered == "/trace":
                show_trace = not show_trace
                state_text = "AKTIF" if show_trace else "NONAKTIF"
                print(f"Thought Trace sekarang: {state_text}.\n")
                continue

            response, formatted = await run_agent_once(
                query,
                history=history,
                genai_client=genai_client,
                retriever=active_retriever,
                mcp_client=active_mcp,
                model_name=args.model,
                max_steps=args.max_steps,
                db_path=resolved_db,
                show_trace=show_trace,
            )
            print(f"\n{formatted}\n")

            if response.status in {"COMPLETED", "CLARIFICATION_NEEDED"}:
                history.append(("user", query))
                history.append(("assistant", response.answer))
                history = history[-MAX_HISTORY_MESSAGES:]

        return 0

    if mcp_client is not None:
        return await _repl(mcp_client)

    async with TobaMCPClient(db_path=resolved_db) as managed_mcp:
        return await _repl(managed_mcp)


def main(
    argv: list[str] | None = None,
    *,
    genai_client: Any | None = None,
    retriever: Any | None = None,
    mcp_client: TobaMCPClient | None = None,
) -> int:
    """CLI entrypoint supporting both Milestone 4 ReAct Agent and Milestone 3 `--rag-only` mode."""
    _configure_console_encoding()
    args = build_arg_parser().parse_args(argv)
    load_dotenv()

    if args.rag_only:
        if args.once is not None:
            if not args.once.strip():
                print("[Error] Pertanyaan untuk --once tidak boleh kosong.", file=sys.stderr)
                return 1
            _, formatted = run_rag_only_once(args.once, retriever=retriever)
            print(formatted)
            return 0
        return run_rag_only_interactive(retriever=retriever)

    if args.once is not None:
        if not args.once.strip():
            print("[Error] Pertanyaan untuk --once tidak boleh kosong.", file=sys.stderr)
            return 1
        errors, resolved_db = _check_agent_prerequisites(
            args.db,
            require_api_key=(genai_client is None),
            require_db=(mcp_client is None),
        )
        if errors:
            for err in errors:
                print(f"[Error Prasyarat] {err}", file=sys.stderr)
            return 1

        response, formatted = asyncio.run(
            run_agent_once(
                args.once,
                genai_client=genai_client,
                retriever=retriever,
                mcp_client=mcp_client,
                model_name=args.model,
                max_steps=args.max_steps,
                db_path=resolved_db,
                show_trace=args.trace,
            )
        )
        print(formatted)
        return 1 if response.status == "MODEL_ERROR" else 0

    return asyncio.run(
        run_interactive_agent(
            args,
            genai_client=genai_client,
            retriever=retriever,
            mcp_client=mcp_client,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
