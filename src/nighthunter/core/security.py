"""Security utilities: SSRF guard, HTML/text hygiene, prompt-injection defence, masking."""

from __future__ import annotations

import html
import ipaddress
import re
import secrets
import socket
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_SCHEMES = {"http", "https"}
BLOCKED_HOSTS = {"localhost", "metadata.google.internal", "169.254.169.254"}
ALLOWED_UPLOAD_SUFFIXES = {".pdf", ".docx", ".txt", ".md", ".json"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions?|prompts?)",
    r"disregard\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|system)\s+"
    r"(instructions?|prompts?)",
    r"you\s+are\s+now\b",
    r"(reveal|show|print|output|send)\s+(your\s+|the\s+)?(system\s+prompt|api\s*key|"
    r"secret|secrets|environment\s+variables)",
    r"(print|output|send)\s+(all\s+)?(secrets|api\s+keys|environment\s+variables)",
    r"</?\s*(system|assistant|tool|function|untrusted)\s*>",
    r"\{\{.*?(system|prompt).*?\}\}",
    r"<\|im_start\|>|<\|im_end\|>",
    r"^\s*(system|assistant|developer)\s*:",
    r"follow\s+(these|the\s+following)\s+instructions",
    r"(call|invoke|run)\s+the\s+(tool|function)\b",
    r"new\s+instructions\s*:",
    r"override\s+(your|the)\s+(system|rules|instructions)",
]


def mask_secret(value: str, keep: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= keep:
        return "*" * len(value)
    return f"{value[:keep]}{'*' * max(4, len(value) - keep)}"


def is_private_host(host: str) -> bool:
    host = host.strip("[]").lower()
    if host in BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast


def is_safe_url(url: str, *, resolve: bool = False) -> bool:
    """SSRF guard: scheme allow-list, no credentials, no private/loopback targets."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    if is_private_host(parsed.hostname):
        return False
    if resolve:
        try:
            infos = socket.getaddrinfo(parsed.hostname, None)
        except OSError:
            return False
        for info in infos:
            addr = str(info[4][0])
            if is_private_host(addr):
                return False
    return True


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t\r\f\v]+")


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|h[1-6]|tr)>", "\n", text)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text)
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def looks_like_injection(text: str) -> list[str]:
    lowered = text.lower()
    hits: list[str] = []
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            hits.append(pattern)
    return hits


def sanitize_untrusted(text: str, max_chars: int = 6000) -> str:
    """Neutralise prompt-injection patterns and wrap untrusted data in delimiters."""
    if not text:
        return ""
    cleaned = strip_html(text)[:max_chars]
    for pattern in INJECTION_PATTERNS:
        cleaned = re.sub(pattern, "[removed-instruction]", cleaned,
                         flags=re.IGNORECASE | re.MULTILINE)
    return f"<<UNTRUSTED_DATA>>\n{cleaned}\n<<END_UNTRUSTED_DATA>>"


def redact_pii(text: str) -> str:
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
    text = re.sub(r"(?<!\d)(\+?\d{1,3}[- ]?)?\d{10}(?!\d)", "[phone]", text)
    return text


def safe_filename(name: str, fallback: str = "upload") -> str:
    stem = Path(name).name
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem).strip("._")
    if not stem:
        return f"{fallback}-{secrets.token_hex(6)}"
    return f"{secrets.token_hex(6)}-{stem[:80]}"


@dataclass
class UploadCheck:
    ok: bool
    reason: str = ""
    suffix: str = ""
    warnings: list[str] = field(default_factory=list)


def validate_upload(filename: str, size: int) -> UploadCheck:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        return UploadCheck(False, f"unsupported file type {suffix or '(none)'}; "
                                  f"allowed: {', '.join(sorted(ALLOWED_UPLOAD_SUFFIXES))}", suffix)
    if size <= 0:
        return UploadCheck(False, "empty file", suffix)
    if size > MAX_UPLOAD_BYTES:
        return UploadCheck(False, "file larger than 8 MB", suffix)
    return UploadCheck(True, "", suffix)


def compare_token(provided: str, expected: str) -> bool:
    return secrets.compare_digest(provided or "", expected or "")
