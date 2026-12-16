"""Perekam jejak wire JSON-RPC 2.0 nyata terhadap server FastMCP stdio (Fase 2 Milestone 4)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
SERVER_PATH = ROOT_DIR / "mcp_server.py"
DEFAULT_JSONL_OUT = ROOT_DIR / "analysis" / "mcp_jsonrpc_trace.jsonl"
DEFAULT_TXT_OUT = ROOT_DIR / "analysis" / "mcp_jsonrpc_trace.txt"


def _has_exclusive_bounds(obj: Any) -> bool:
    """Periksa secara rekursif apakah skema JSON masih mengandung exclusiveMinimum/Maximum."""
    if isinstance(obj, dict):
        if "exclusiveMinimum" in obj or "exclusiveMaximum" in obj:
            return True
        return any(_has_exclusive_bounds(val) for val in obj.values())
    if isinstance(obj, list):
        return any(_has_exclusive_bounds(item) for item in obj)
    return False


def capture_jsonrpc_session(
    db_path: Path | None = None,
    write_files: bool = True,
    jsonl_out: Path = DEFAULT_JSONL_OUT,
    txt_out: Path = DEFAULT_TXT_OUT,
) -> dict[str, Any]:
    """Jalankan mcp_server.py via stdio dan rekam pertukaran JSON-RPC 2.0 mentah."""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if db_path is not None:
        env["TOBA_OPERATIONAL_DB"] = str(db_path.resolve())

    proc = subprocess.Popen(
        [sys.executable, str(SERVER_PATH)],
        cwd=str(ROOT_DIR),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
        env=env,
    )
    assert proc.stdin is not None
    assert proc.stdout is not None
    assert proc.stderr is not None

    frames: list[dict[str, Any]] = []

    def send(msg: dict[str, Any]) -> None:
        line = json.dumps(msg, ensure_ascii=False)
        frames.append({"direction": "C>S", "payload": msg})
        proc.stdin.write(line + "\n")
        proc.stdin.flush()

    def recv(expected_id: int) -> dict[str, Any]:
        while True:
            raw_line = proc.stdout.readline()
            if not raw_line:
                stderr_tail = proc.stderr.read()
                raise RuntimeError(
                    f"Server MCP menutup stdout sebelum mengirim id={expected_id}. "
                    f"stderr={stderr_tail!r}"
                )
            stripped = raw_line.strip()
            if not stripped:
                continue
            parsed = json.loads(stripped)
            frames.append({"direction": "S>C", "payload": parsed})
            if parsed.get("id") == expected_id:
                return parsed

    try:
        # 1. Handshake initialize + notifications/initialized
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "toba-jsonrpc-audit", "version": "0.1"},
                },
            }
        )
        init_resp = recv(1)
        assert "result" in init_resp, f"initialize gagal: {init_resp}"

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})

        # 2. Penemuan alat (tools/list)
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        list_resp = recv(2)
        tools = list_resp["result"]["tools"]
        tool_names = [t["name"] for t in tools]
        assert set(tool_names) == {
            "cek_detail_lokasi",
            "cari_katalog_wisata",
            "optimasi_paket_wisata",
            "hitung_rute_optimal",
        }, f"Daftar alat tidak sesuai: {tool_names}"
        assert not _has_exclusive_bounds(list_resp["result"]), (
            "Ditemukan exclusiveMinimum/exclusiveMaximum pada inputSchema MCP."
        )

        # 3. Panggilan sukses bernilai nol sah: Bukit Pahoda (Gratis, isError: false)
        send(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "cek_detail_lokasi",
                    "arguments": {"nama_atau_id": "Bukit Pahoda"},
                },
            }
        )
        pahoda_resp = recv(3)
        assert pahoda_resp["result"]["isError"] is False

        # 4. Panggilan sukses: Pantai Pasir Putih Lumban Bul-bul Balige
        send(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "cek_detail_lokasi",
                    "arguments": {"nama_atau_id": "Pantai Pasir Putih Lumban Bul-bul Balige"},
                },
            }
        )
        lumban_resp = recv(4)
        assert lumban_resp["result"]["isError"] is False

        # 5. Panggilan gagal domain (ToolError -> isError: true): simpul tidak valid
        send(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "hitung_rute_optimal",
                    "arguments": {
                        "titik_awal": "Balige Utara",
                        "daftar_tujuan": ["Muara", "Parapat"],
                    },
                },
            }
        )
        bad_route_resp = recv(5)
        assert bad_route_resp["result"]["isError"] is True

        # 6. Pemulihan ke simpul resmi -> isError: false, 50.0 km
        send(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "hitung_rute_optimal",
                    "arguments": {
                        "titik_awal": "Balige",
                        "daftar_tujuan": ["Muara", "Parapat"],
                    },
                },
            }
        )
        fixed_route_resp = recv(6)
        assert fixed_route_resp["result"]["isError"] is False

        # 7. Galat protokol JSON-RPC (-32601 Method not found)
        send({"jsonrpc": "2.0", "id": 7, "method": "tools/execute", "params": {}})
        proto_err_resp = recv(7)
        assert proto_err_resp["error"]["code"] == -32601

        proc.stdin.close()
        proc.wait(timeout=5)
        stderr_output = proc.stderr.read()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)

    assert "Traceback" not in stderr_output, f"Ditemukan traceback pada stderr: {stderr_output}"

    if write_files:
        jsonl_out.parent.mkdir(parents=True, exist_ok=True)
        jsonl_out.write_text(
            "\n".join(json.dumps(f, ensure_ascii=False) for f in frames) + "\n",
            encoding="utf-8",
        )
        txt_lines = [
            f"{frame['direction']} {json.dumps(frame['payload'], ensure_ascii=False)}"
            for frame in frames
        ]
        txt_out.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")

    return {
        "frame_count": len(frames),
        "tool_names": tool_names,
        "frames": frames,
        "stderr": stderr_output,
        "returncode": proc.returncode,
    }


if __name__ == "__main__":
    summary = capture_jsonrpc_session(write_files=True)
    print(f"Jejak JSON-RPC 2.0 stdio terekam: {summary['frame_count']} frame.")
    print(f"Alat terdaftar: {summary['tool_names']}")
    print(f"JSONL: {DEFAULT_JSONL_OUT}")
    print(f"TXT  : {DEFAULT_TXT_OUT}")
