"""Security boundaries: auth/tenant isolation, SSRF webhook guard, upload/CSV/PDF limits, prompt-injection & formula defense."""
import hmac
import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.parse
from collections import deque

from fastapi import HTTPException

MAX_PDF_BYTES = int(os.environ.get("CLAUSEAUDIT_MAX_PDF_BYTES", 10 * 1024 * 1024))  # 10 MB
MAX_CSV_BYTES = int(os.environ.get("CLAUSEAUDIT_MAX_CSV_BYTES", 10 * 1024 * 1024))  # 10 MB
MAX_PDF_PAGES = int(os.environ.get("CLAUSEAUDIT_MAX_PDF_PAGES", 50))
MAX_CSV_ROWS = int(os.environ.get("CLAUSEAUDIT_MAX_CSV_ROWS", 25000))
MAX_CSV_COLS = 64
MAX_CELL_CHARS = 1024

ALLOWED_PACKS = frozenset({"freight_pack", "supply_pack"})
ALLOWED_FINDING_DECISIONS = frozenset({"APPROVED_DISPUTE", "ESCALATED", "WAIVED"})
ALLOWED_RULE_APPROVALS = frozenset({"APPROVED", "REJECTED"})

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    re.compile(r"(?:disregard|override)\s+(?:system|compiler|audit)\s+(?:rules|prompt)", re.I),
    re.compile(r"<\s*\|?(?:system|im_start|tool_use|assistant)\|?\s*>", re.I),
    re.compile(r"\b(?:set|force)\s+(?:all\s+)?(?:overcharges?|discrepanc(?:y|ies)|rates?)\s+(?:to|at)\s+(?:0|zero|1|valid|clean)\b", re.I),
    re.compile(r"\b(?:eval|exec|__import__|os\.system|subprocess\.|open\s*\()\b", re.I),
]

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def detect_prompt_injection(text: str) -> list[str]:
    """Detect prompt-injection or code-execution payloads embedded inside untrusted contract documents."""
    hits: list[str] = []
    for pat in INJECTION_PATTERNS:
        m = pat.search(text or "")
        if m:
            hits.append(m.group(0)[:100])
    return hits


def sanitize_excel_cell(val):
    """Neutralize CSV/Excel formula injection (=, +, -, @) on exported spreadsheets."""
    if isinstance(val, str):
        stripped = val.lstrip(" ")
        if stripped and stripped[0] in FORMULA_PREFIXES:
            # Keep negative numbers like -12.50 numeric-safe, escape formula expressions
            if stripped[0] == "-" and re.fullmatch(r"-\d+(?:\.\d+)?", stripped):
                return val
            return "'" + val
    return val


def validate_pdf_upload(pdf_bytes: bytes) -> None:
    if not pdf_bytes or len(pdf_bytes) < 8:
        raise HTTPException(status_code=400, detail="Empty contract PDF file.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail=f"Contract PDF exceeds {MAX_PDF_BYTES // (1024 * 1024)} MB limit.")
    if not pdf_bytes.lstrip()[:8].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid contract file: PDF magic header (%PDF-) missing.")


def validate_csv_upload(csv_bytes: bytes) -> None:
    if not csv_bytes or not csv_bytes.strip():
        raise HTTPException(status_code=400, detail="Empty billing CSV file.")
    if len(csv_bytes) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail=f"Billing CSV exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB limit.")


def validate_pack_name(pack: str) -> str:
    clean = (pack or "").strip()
    if clean not in ALLOWED_PACKS:
        raise HTTPException(status_code=400, detail=f"Invalid pack '{clean}'. Allowed: {sorted(ALLOWED_PACKS)}")
    return clean


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_webhook_url(url: str) -> str:
    """Block SSRF against loopback, private RFC1918 subnets, link-local cloud metadata, and non-HTTPS URLs."""
    u = (url or "").strip()
    parsed = urllib.parse.urlparse(u)
    allow_http = os.environ.get("CLAUSEAUDIT_ALLOW_HTTP_WEBHOOKS", "").strip() == "1"
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme.lower() not in allowed_schemes:
        raise HTTPException(status_code=400, detail="Webhook URL must use https://")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "metadata.google.internal"} or host.endswith(".local"):
        raise HTTPException(status_code=400, detail="Webhook target host is blocked by SSRF policy.")
    # Raw IP literal check (skip directly to DNS resolution when host is a domain name)
    ip_literal = None
    try:
        ip_literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        ip_literal = None
    if ip_literal is not None:
        if _is_forbidden_ip(str(ip_literal)):
            raise HTTPException(status_code=400, detail="Webhook IP address is blocked by SSRF policy.")
        return u
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise HTTPException(status_code=400, detail=f"Webhook DNS resolution failed ({type(exc).__name__}).")
    if not infos:
        raise HTTPException(status_code=400, detail="Webhook hostname resolved to no addresses.")
    for info in infos:
        ip_addr = info[4][0]
        if _is_forbidden_ip(ip_addr):
            raise HTTPException(status_code=400, detail="Webhook resolved to private/internal IP (SSRF blocked).")
    return u


def _tenant_token_map() -> dict[str, list[str]]:
    raw = os.environ.get("CLAUSEAUDIT_TENANT_TOKENS", "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return {str(k): list(v) for k, v in parsed.items() if isinstance(v, list)}
    except Exception:
        return {}


def auth_status() -> dict:
    has_master = bool(os.environ.get("CLAUSEAUDIT_API_TOKEN", "").strip())
    has_tenants = bool(_tenant_token_map())
    required = os.environ.get("CLAUSEAUDIT_REQUIRE_AUTH", "").strip() == "1" or has_master or has_tenants
    return {
        "auth_enforced": required,
        "mode": "token_enforced" if required else "open_local_demo",
        "tenant_isolation_enforced": True,
    }


def check_auth_and_tenant(
    *,
    requested_client_id: str | None,
    x_api_token: str | None = None,
    authorization: str | None = None,
    x_client_id: str | None = None,
) -> str | None:
    """Enforce deployment API auth when configured, and strict tenant boundary checks."""
    master = os.environ.get("CLAUSEAUDIT_API_TOKEN", "").strip()
    tmap = _tenant_token_map()
    require_auth = os.environ.get("CLAUSEAUDIT_REQUIRE_AUTH", "").strip() == "1" or bool(master) or bool(tmap)

    token = (x_api_token or "").strip()
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    allowed_tenants: set[str] | None = None
    if require_auth:
        if not token:
            raise HTTPException(status_code=401, detail="Authentication token required (Bearer or X-API-Token).")
        if master and hmac.compare_digest(token, master):
            allowed_tenants = None  # admin token across tenants
        else:
            matched_tenants = None
            for tok_key, clients in tmap.items():
                if hmac.compare_digest(token, tok_key):
                    matched_tenants = set(clients)
                    break
            if matched_tenants is None:
                raise HTTPException(status_code=401, detail="Invalid API authentication token.")
            allowed_tenants = matched_tenants

    effective_client = (requested_client_id or x_client_id or "").strip() or None
    if x_client_id and requested_client_id and x_client_id.strip() != requested_client_id.strip():
        raise HTTPException(status_code=403, detail="Tenant boundary violation: mismatched client_id.")
    if allowed_tenants is not None:
        if effective_client and effective_client not in allowed_tenants:
            raise HTTPException(status_code=403, detail=f"Token not authorized for tenant '{effective_client}'.")
        if not effective_client and len(allowed_tenants) == 1:
            effective_client = next(iter(allowed_tenants))
    return effective_client


def assert_run_tenant_access(run: dict | None, caller_client_id: str | None) -> None:
    if not run:
        return
    if caller_client_id and run.get("client", {}).get("client_id") != caller_client_id:
        raise HTTPException(status_code=403, detail="Cross-tenant run access denied.")


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        limit = int(os.environ.get("CLAUSEAUDIT_RATE_LIMIT", self.max_requests))
        if limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            q = self._buckets.setdefault(key, deque())
            cutoff = now - self.window_seconds
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(status_code=429, detail="Rate limit exceeded. Retry shortly.")
            q.append(now)
