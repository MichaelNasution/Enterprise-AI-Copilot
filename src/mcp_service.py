"""Pengelola layanan FastMCP aman-konkurensi dan pemeriksa kesehatan sistem (Milestone 5)."""

from __future__ import annotations

import asyncio
import os
import sqlite3
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv

from src.build_operational_db import DEFAULT_DB_PATH
from src.guardrails import ALLOWED_MCP_TOOLS
from src.mcp_client import DiscoveredTool, MCPCallOutcome, TobaMCPClient


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CHROMA_DIR = ROOT_DIR / "data" / "chroma_db"
DEFAULT_COLLECTION_NAME = "toba_knowledge_base"


class ManagedMCPService:
    """Wrapper aman-konkurensi untuk berbagi koneksi TobaMCPClient di Gradio."""

    def __init__(
        self,
        *,
        db_path: Path | None = None,
        in_memory_server: Any | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.db_path = db_path
        self.in_memory_server = in_memory_server
        self.timeout_seconds = timeout_seconds
        self._client: TobaMCPClient | None = None
        self._lock: asyncio.Lock | None = None
        self._bound_loop: asyncio.AbstractEventLoop | None = None
        self._cached_tools: list[DiscoveredTool] | None = None

    def _reset_loop_binding_if_needed(self) -> asyncio.Lock:
        """Pastikan lock dan klien terikat pada event loop yang sedang aktif."""
        running_loop = asyncio.get_running_loop()
        if self._bound_loop is not running_loop or self._lock is None:
            # Jika loop sebelumnya sudah berbeda, lepaskan referensi lama tanpa await lintas loop.
            self._client = None
            self._cached_tools = None
            self._lock = asyncio.Lock()
            self._bound_loop = running_loop
        return self._lock

    def _new_client(self) -> TobaMCPClient:
        """Buat instance TobaMCPClient baru sesuai konfigurasi produksi atau uji."""
        return TobaMCPClient(
            in_memory_server=self.in_memory_server,
            db_path=self.db_path,
            timeout_seconds=self.timeout_seconds,
        )

    async def _ensure_connected_locked(self) -> TobaMCPClient:
        """Pastikan koneksi klien MCP aktif (dipanggil di bawah self._lock)."""
        if self._client is not None and self._client.is_connected:
            return self._client
        client = self._new_client()
        await client.__aenter__()
        self._client = client
        return client

    async def _reconnect_locked(self) -> TobaMCPClient:
        """Tutup klien lama bila masih terbuka lalu sambungkan ulang subproses MCP."""
        old = self._client
        self._client = None
        self._cached_tools = None
        if old is not None:
            try:
                await old.__aexit__(None, None, None)
            except Exception:
                pass
        return await self._ensure_connected_locked()

    async def list_tools(self, *, force_refresh: bool = False) -> list[DiscoveredTool]:
        """Temukan alat dari server MCP secara aman di bawah lock konkurensi."""
        lock = self._reset_loop_binding_if_needed()
        async with lock:
            if self._cached_tools is not None and not force_refresh and self._client is not None:
                return list(self._cached_tools)
            try:
                client = await self._ensure_connected_locked()
                tools = await client.list_tools()
            except Exception:
                client = await self._reconnect_locked()
                tools = await client.list_tools()
            self._cached_tools = list(tools)
            return list(tools)

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> MCPCallOutcome:
        """Panggil satu alat MCP secara seri aman dengan auto-reconnect jika pipe terputus."""
        lock = self._reset_loop_binding_if_needed()
        async with lock:
            client = await self._ensure_connected_locked()
            outcome = await client.call_tool(tool_name, arguments)
            if outcome.is_error and "TOOL_ERROR: Gagal memanggil" in outcome.text:
                lower_txt = outcome.text.lower()
                if any(tok in lower_txt for tok in ("closed", "eof", "broken pipe", "not connected", "transport")):
                    client = await self._reconnect_locked()
                    outcome = await client.call_tool(tool_name, arguments)
            return outcome

    async def aclose(self) -> None:
        """Tutup koneksi klien MCP dengan aman jika masih berada pada event loop yang sama."""
        if self._client is None:
            return
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            self._client = None
            return
        if self._bound_loop is running_loop and self._lock is not None:
            async with self._lock:
                client = self._client
                self._client = None
                self._cached_tools = None
                if client is not None:
                    try:
                        await client.__aexit__(None, None, None)
                    except Exception:
                        pass
        else:
            self._client = None
            self._cached_tools = None

    async def check_mcp_health(self) -> dict[str, Any]:
        """Periksa konektivitas langsung server FastMCP dan daftar alat yang terdaftar."""
        try:
            tools = await self.list_tools(force_refresh=True)
            names = sorted(t.name for t in tools)
            return {
                "status": "ready",
                "tool_count": len(names),
                "tools": names,
                "message": f"FastMCP terhubung ({len(names)} alat siap).",
            }
        except Exception as exc:
            return {
                "status": "error",
                "tool_count": 0,
                "tools": [],
                "message": f"Server MCP gagal merespons ({type(exc).__name__}).",
            }


def get_system_health(
    *,
    db_path: Path | None = None,
    chroma_dir: Path | str | None = None,
    has_injected_genai_client: bool = False,
    model_name: str | None = None,
    mcp_tool_names: list[str] | None = None,
) -> dict[str, Any]:
    """Periksa status aktual komponen Gemini, ChromaDB, SQLite, dan FastMCP tanpa bocor rahasia."""
    load_dotenv()

    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    active_model = (
        (model_name or os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite"
    )
    if has_injected_genai_client:
        gemini_status = {
            "status": "ready",
            "model": active_model,
            "detail": "Klien uji terinjeksi aktif.",
        }
    elif google_key or gemini_key:
        gemini_status = {
            "status": "configured",
            "model": active_model,
            "detail": "Kunci API terkonfigurasi via .env.",
        }
    else:
        gemini_status = {
            "status": "missing",
            "model": active_model,
            "detail": "GEMINI_API_KEY / GOOGLE_API_KEY belum terisi. Gunakan mode RAG-Only (Offline).",
        }

    # Cek SQLite operasional (mode read-only)
    env_db = os.environ.get("TOBA_OPERATIONAL_DB", "").strip()
    resolved_db = (db_path or (Path(env_db) if env_db else DEFAULT_DB_PATH)).resolve()
    if resolved_db.is_file():
        try:
            conn = sqlite3.connect(f"{resolved_db.as_uri()}?mode=ro", uri=True, timeout=3.0)
            try:
                total_places = int(conn.execute("SELECT COUNT(*) FROM places").fetchone()[0])
            finally:
                conn.close()
            sqlite_status = {
                "status": "ready",
                "record_count": total_places,
                "detail": f"{total_places} record tersedia (mode=ro).",
            }
        except sqlite3.Error as exc:
            sqlite_status = {
                "status": "error",
                "record_count": 0,
                "detail": f"Gagal membaca basis data operasional ({type(exc).__name__}).",
            }
    else:
        sqlite_status = {
            "status": "missing",
            "record_count": 0,
            "detail": "Basis data operasional belum dibangun.",
        }

    # Cek ChromaDB persisten tanpa memuat bobot embedding berat
    env_chroma = os.environ.get("TOBA_CHROMA_DIR", "").strip()
    resolved_chroma = Path(chroma_dir or env_chroma or DEFAULT_CHROMA_DIR).resolve()
    if resolved_chroma.exists():
        try:
            chroma_client = chromadb.PersistentClient(path=str(resolved_chroma))
            collection = chroma_client.get_collection(name=DEFAULT_COLLECTION_NAME)
            chunk_count = int(collection.count())
            rag_status = {
                "status": "ready",
                "chunk_count": chunk_count,
                "detail": f"ChromaDB aktif ({chunk_count:,} chunk).".replace(",", "."),
            }
        except Exception as exc:
            rag_status = {
                "status": "error",
                "chunk_count": 0,
                "detail": f"Koleksi ChromaDB gagal dibuka ({type(exc).__name__}).",
            }
    else:
        rag_status = {
            "status": "missing",
            "chunk_count": 0,
            "detail": "Direktori ChromaDB belum tersedia.",
        }

    if mcp_tool_names is not None:
        mcp_status = {
            "status": "ready" if mcp_tool_names else "error",
            "tools": sorted(mcp_tool_names),
            "detail": f"{len(mcp_tool_names)} alat FastMCP terhubung.",
        }
    elif sqlite_status["status"] == "ready":
        mcp_status = {
            "status": "standby",
            "tools": sorted(ALLOWED_MCP_TOOLS),
            "detail": "4 alat FastMCP siap (stdio JSON-RPC).",
        }
    else:
        mcp_status = {
            "status": "degraded",
            "tools": sorted(ALLOWED_MCP_TOOLS),
            "detail": "Alat MCP menunggu basis data operasional.",
        }

    return {
        "gemini": gemini_status,
        "sqlite": sqlite_status,
        "rag": rag_status,
        "mcp": mcp_status,
    }
