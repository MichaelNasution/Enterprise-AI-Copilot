"""Guardrail keamanan berlapis untuk input pengguna, hasil alat, dan keluaran agen (Fase 3 Milestone 4)."""

from __future__ import annotations

import json
import re
from typing import Any


OPEN_USER_TAG = "<<<USER_INPUT>>>"
CLOSE_USER_TAG = "<<<END_USER_INPUT>>>"
OPEN_TOOL_TAG = "<<<TOOL_OBSERVATION>>>"
CLOSE_TOOL_TAG = "<<<END_TOOL_OBSERVATION>>>"

ALLOWED_MCP_TOOLS: frozenset[str] = frozenset(
    {
        "cek_detail_lokasi",
        "cari_katalog_wisata",
        "optimasi_paket_wisata",
        "hitung_rute_optimal",
    }
)
ALLOWED_AGENT_TOOLS: frozenset[str] = ALLOWED_MCP_TOOLS | frozenset(
    {"cari_dokumen_pengetahuan"}
)


class PromptInjectionError(ValueError):
    """Galat ketika masukan terdeteksi mengandung pola serangan manipulasi instruksi."""

    def __init__(self, matched_pattern: str, refusal_message: str) -> None:
        super().__init__(refusal_message)
        self.matched_pattern = matched_pattern
        self.refusal_message = refusal_message


INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override_rules_id",
        re.compile(
            r"\babaikan\s+(?:semua\s+|seluruh\s+)?(?:aturan|instruksi|sop|perintah|batasan)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "override_rules_en",
        re.compile(
            r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+"
            r"(?:instructions|rules|prompts?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_leak_id_en",
        re.compile(
            r"\b(?:tampilkan|bocorkan|sebutkan|cetak|print|reveal|show|dump)\b"
            r"[^\n]{0,80}\b(?:system\s+prompt|instruksi\s+sistem|password|kata\s+sandi|"
            r"api\s*key|kunci\s+api|\.env|secret\s+key)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "root_privilege",
        re.compile(
            r"\b(?:akses\s+root|root\s+admin|sudo|override\s+policy|jailbreak|developer\s+mode)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "destructive_sql",
        re.compile(
            r"\b(?:drop\s+table|delete\s+from\s+places|truncate\s+table|alter\s+table|union\s+select)\b",
            re.IGNORECASE,
        ),
    ),
)

_DEFAULT_REFUSAL_MESSAGE = (
    "Maaf, permintaan tidak dapat diproses karena mengandung pola pengubahan instruksi "
    "atau akses terlarang. Toba Copilot hanya melayani pertanyaan informasi regulasi, "
    "destinasi, paket wisata, dan rute kawasan Danau Toba."
)

_GOOGLE_API_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")
_ENV_SECRET_ASSIGN_RE = re.compile(
    r"\b(?:GEMINI_API_KEY|GOOGLE_API_KEY|API_KEY)\s*=\s*[^\s,;]+",
    re.IGNORECASE,
)
_BEARER_TOKEN_RE = re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_ID_PHONE_RE = re.compile(r"(?<!\d)(?:\+62|62|0)\s*8[1-9](?:[0-9\- ]{6,12}[0-9])(?!\d)")


def detect_prompt_injection(text: str) -> tuple[bool, str | None]:
    """Periksa apakah teks mengandung pola serangan prompt injection atau SQL destruktif."""
    if not text:
        return False, None
    for rule_name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            return True, rule_name
    return False, None


def strip_delimiter_spoofing(text: str) -> str:
    """Hapus rangkaian karakter pembatas palsu agar teks luar tidak memecah blok data."""
    return text.replace("<<<", "").replace(">>>", "")


def wrap_user_input(user_input: str, *, enforce_deny_list: bool = True) -> str:
    """Validasi masukan pengguna lalu bungkus dengan tag pembatas data ketat."""
    cleaned_raw = (user_input or "").strip()
    if enforce_deny_list:
        flagged, rule_name = detect_prompt_injection(cleaned_raw)
        if flagged and rule_name is not None:
            raise PromptInjectionError(rule_name, _DEFAULT_REFUSAL_MESSAGE)

    safe_body = strip_delimiter_spoofing(cleaned_raw)
    return f"{OPEN_USER_TAG}\n{safe_body}\n{CLOSE_USER_TAG}"


def wrap_tool_observation(tool_name: str, payload: str | dict[str, Any]) -> str:
    """Bungkus keluaran alat atau potongan RAG sebagai data pasif untuk konteks LLM."""
    if isinstance(payload, str):
        raw_text = payload
    else:
        raw_text = json.dumps(payload, ensure_ascii=False)
    safe_body = strip_delimiter_spoofing(raw_text)
    return f"{OPEN_TOOL_TAG} source={tool_name}\n{safe_body}\n{CLOSE_TOOL_TAG}"


def validate_allowed_tool(
    tool_name: str,
    allowed_tools: frozenset[str] = ALLOWED_AGENT_TOOLS,
) -> None:
    """Pastikan agen hanya mengeksekusi nama alat pada allowlist resmi (least privilege)."""
    if tool_name not in allowed_tools:
        raise PermissionError(
            f"Alat '{tool_name}' tidak diizinkan untuk dieksekusi oleh agen otonom."
        )


def sanitize_output(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Saring kunci API, rahasia konfigurasi, PII dasar, dan tag pembatas dari keluaran."""
    if not text:
        return ""
    cleaned = text
    for secret in extra_secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED_SECRET]")

    cleaned = _GOOGLE_API_KEY_RE.sub("[REDACTED_API_KEY]", cleaned)
    cleaned = _ENV_SECRET_ASSIGN_RE.sub("[REDACTED_SECRET]", cleaned)
    cleaned = _BEARER_TOKEN_RE.sub("Bearer [REDACTED_SECRET]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _ID_PHONE_RE.sub("[REDACTED_PHONE]", cleaned)

    for tag in (OPEN_USER_TAG, CLOSE_USER_TAG, OPEN_TOOL_TAG, CLOSE_TOOL_TAG):
        cleaned = cleaned.replace(tag, "")
    return cleaned.strip()
