"""Klien FastMCP terstandar untuk menghubungkan agent_core.py ke mcp_server.py (Fase 4)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import fastmcp
from fastmcp.client.transports import StdioTransport

from src.guardrails import ALLOWED_MCP_TOOLS, validate_allowed_tool


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_MCP_SERVER_PATH = ROOT_DIR / "mcp_server.py"
DEFAULT_MCP_TIMEOUT_SEC = 15.0


@dataclass(frozen=True)
class DiscoveredTool:
    """Metadata alat yang ditemukan secara dinamis dari server MCP melalui tools/list."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class MCPCallOutcome:
    """Hasil terstruktur dari satu pemanggilan alat MCP (termasuk galat/timeout aman)."""

    tool_name: str
    arguments: dict[str, Any]
    is_error: bool
    text: str
    structured: dict[str, Any] | None = None


class TobaMCPClient:
    """Pengelola siklus hidup klien FastMCP via stdio atau server in-memory untuk pengujian."""

    def __init__(
        self,
        *,
        server_script: Path | None = None,
        in_memory_server: Any | None = None,
        db_path: Path | None = None,
        timeout_seconds: float | None = None,
        allowed_tools: frozenset[str] = ALLOWED_MCP_TOOLS,
    ) -> None:
        self.server_script = server_script or DEFAULT_MCP_SERVER_PATH
        self.in_memory_server = in_memory_server
        self.db_path = db_path
        if timeout_seconds is not None:
            self.timeout_seconds = float(timeout_seconds)
        else:
            raw_timeout = os.environ.get("TOBA_MCP_TIMEOUT_SEC", "").strip()
            self.timeout_seconds = float(raw_timeout) if raw_timeout else DEFAULT_MCP_TIMEOUT_SEC
        self.allowed_tools = allowed_tools
        self._client: fastmcp.Client | None = None

    @property
    def is_connected(self) -> bool:
        """Apakah sesi klien MCP saat ini aktif."""
        return self._client is not None

    def _build_client(self) -> fastmcp.Client:
        """Susun klien FastMCP dengan transport in-memory atau subproses stdio."""
        if self.in_memory_server is not None:
            return fastmcp.Client(self.in_memory_server)

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        if self.db_path is not None:
            env["TOBA_OPERATIONAL_DB"] = str(self.db_path.resolve())

        transport = StdioTransport(
            command=sys.executable,
            args=[str(self.server_script.resolve())],
            env=env,
            cwd=str(ROOT_DIR),
        )
        return fastmcp.Client(transport)

    async def __aenter__(self) -> TobaMCPClient:
        client = self._build_client()
        await asyncio.wait_for(client.__aenter__(), timeout=self.timeout_seconds)
        self._client = client
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        client = self._client
        self._client = None
        if client is not None:
            await client.__aexit__(exc_type, exc, tb)

    async def list_tools(self) -> list[DiscoveredTool]:
        """Temukan alat dari server MCP dan saring ketat menggunakan allowlist resmi."""
        if self._client is None:
            raise RuntimeError("TobaMCPClient belum terhubung. Gunakan 'async with TobaMCPClient()'.")

        raw_tools = await asyncio.wait_for(
            self._client.list_tools(), timeout=self.timeout_seconds
        )
        discovered: list[DiscoveredTool] = []
        for tool in raw_tools:
            if tool.name not in self.allowed_tools:
                continue
            schema = getattr(tool, "input_schema", None)
            if schema is None:
                schema = getattr(tool, "inputSchema", None) or {}
            discovered.append(
                DiscoveredTool(
                    name=tool.name,
                    description=(tool.description or "").strip(),
                    input_schema=dict(schema),
                )
            )
        return discovered

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> MCPCallOutcome:
        """Panggil satu alat MCP secara aman dan konversikan error/timeout menjadi observasi."""
        if self._client is None:
            raise RuntimeError("TobaMCPClient belum terhubung. Gunakan 'async with TobaMCPClient()'.")

        validate_allowed_tool(tool_name, allowed_tools=self.allowed_tools)
        clean_args = dict(arguments or {})

        try:
            res = await asyncio.wait_for(
                self._client.call_tool(tool_name, clean_args, raise_on_error=False),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError:
            return MCPCallOutcome(
                tool_name=tool_name,
                arguments=clean_args,
                is_error=True,
                text=(
                    f"TOOL_TIMEOUT: Pemanggilan alat '{tool_name}' melebihi batas waktu "
                    f"{self.timeout_seconds:.1f} detik."
                ),
                structured=None,
            )
        except Exception as exc:
            return MCPCallOutcome(
                tool_name=tool_name,
                arguments=clean_args,
                is_error=True,
                text=f"TOOL_ERROR: Gagal memanggil '{tool_name}': {exc}",
                structured=None,
            )

        is_error = bool(getattr(res, "is_error", False))
        structured = getattr(res, "structured_content", None)

        text_parts: list[str] = []
        for item in getattr(res, "content", None) or []:
            item_text = getattr(item, "text", None)
            if item_text:
                text_parts.append(str(item_text))
        text = "\n".join(text_parts).strip()

        if not text and structured is not None:
            text = json.dumps(structured, ensure_ascii=False)

        if structured is None and not is_error and text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    structured = parsed
            except json.JSONDecodeError:
                pass

        return MCPCallOutcome(
            tool_name=tool_name,
            arguments=clean_args,
            is_error=is_error,
            text=text,
            structured=structured if isinstance(structured, dict) else None,
        )
