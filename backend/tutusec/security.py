"""Authentication, signed scope tokens, SSRF checks and secret redaction."""
import base64
import hashlib
import hmac
import ipaddress
import json
import re
import socket
import threading
import time
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

bearer = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def sign(payload: dict, key: str, purpose: str) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    mac = hmac.new(key.encode(), f"{purpose}.{body}".encode(), hashlib.sha256).digest()
    return f"{body}.{_b64(mac)}"


def unsign(token: str, key: str, purpose: str) -> dict | None:
    try:
        body, mac = token.split(".")
        expected = hmac.new(key.encode(), f"{purpose}.{body}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(mac)):
            return None
        payload = json.loads(_unb64(body))
        return payload if payload.get("exp", 0) > time.time() else None
    except (ValueError, TypeError):
        return None


def _vault() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hmac.new(get_settings().signing_key.encode(), b"assessment-secrets", hashlib.sha256).digest()))


def seal(data: dict | None) -> dict | None:
    """Encrypt sign-in details for the short time they wait in the database."""
    return {"sealed": _vault().encrypt(json.dumps(data).encode()).decode()} if data else None


def unseal(data: dict | None) -> dict:
    if not data:
        return {}
    try:
        return json.loads(_vault().decrypt(data["sealed"].encode()))
    except (InvalidToken, KeyError) as e:
        raise ValueError("The saved sign-in details could not be read") from e


def issue_session() -> tuple[str, int]:
    s = get_settings()
    exp = int(time.time()) + s.session_hours * 3600
    return sign({"sub": "owner", "exp": exp}, s.signing_key, "session"), exp


def require_owner(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if creds and unsign(creds.credentials, get_settings().signing_key, "session"):
        return "owner"
    raise HTTPException(401, "Your session has expired or is not valid. Sign in again.", headers={"WWW-Authenticate": "Bearer"})


class LoginThrottle:
    """Fixed window limit on failed sign-ins per client, plus a global ceiling."""

    def __init__(self, per_client: int = 8, overall: int = 60, window: int = 300):
        self.per_client, self.overall, self.window = per_client, overall, window
        self.fails: list[tuple[float, str]] = []
        self.lock = threading.Lock()

    def check(self, client: str) -> None:
        with self.lock:
            cutoff = time.time() - self.window
            self.fails = [f for f in self.fails if f[0] > cutoff]
            if sum(c == client for _, c in self.fails) >= self.per_client or len(self.fails) >= self.overall:
                raise HTTPException(429, "Too many failed sign-in attempts. Wait five minutes and try again.")

    def fail(self, client: str) -> None:
        with self.lock:
            self.fails.append((time.time(), client))


throttle = LoginThrottle()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# --- Target scope -----------------------------------------------------------

class TargetError(ValueError):
    """The target may not be tested; the message is safe to show."""


def split_target(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise TargetError("Enter a full address starting with http:// or https://")
    if parts.username or parts.password:
        raise TargetError("Remove the username and password from the address")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as e:
        raise TargetError("The port number is not valid") from e
    return parts.scheme, parts.hostname.lower().rstrip("."), port


def is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    mapped = getattr(addr, "ipv4_mapped", None) or getattr(addr, "sixtofour", None)
    if mapped:
        addr = mapped
    if addr.version == 6 and addr in ipaddress.ip_network("64:ff9b::/96"):
        addr = ipaddress.ip_address(int(addr) & 0xFFFFFFFF)
    return addr.is_global and not addr.is_multicast and not addr.is_reserved


def check_target(url: str) -> dict:
    """Validate a target. Returns {host, port, private}. Private addresses need an operator allowlist entry."""
    _, host, port = split_target(url)
    listed = f"{host}:{port}" in get_settings().private_targets
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except OSError as e:
        raise TargetError(f"{host} could not be found. Check the address.") from e
    if any(ipaddress.ip_address(ip.split("%")[0]).is_link_local for ip in ips):
        raise TargetError(f"{host} is a link-local address, which includes cloud metadata services. It can never be tested.")
    if listed:
        return {"host": host, "port": port, "private": True}
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise TargetError(
            f"{host} points to a private, local or reserved network address, so testing it is blocked. "
            f"To test your own local app, the operator can add {host}:{port} to TUTUSEC_ALLOWED_PRIVATE_TARGETS."
        )
    return {"host": host, "port": port, "private": False}


def scope_token(url: str, ttl: int) -> str:
    """Credential for the scope proxy: permits exactly one host:port until it expires."""
    _, host, port = split_target(url)
    s = get_settings()
    return sign({"host": host, "port": port, "exp": int(time.time()) + ttl}, s.signing_key, "scope")


# --- Redaction --------------------------------------------------------------

_SECRET_VALUE = re.compile(
    r"(?i)((?:[\w-]*(?:secret|passw(?:or)?d|pwd|token|api[_-]?key|private[_-]?key|access[_-]?key|service[_-]?role|credential)[\w-]*)"
    r"[\"']?\s*(?::=|=>|=|:)\s*[\"'`]?)([^\s\"'`,;)}]{6,})"
)
_KNOWN = re.compile(
    r"(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{16,}|[sr]k_(?:live|test)_[A-Za-z0-9]{10,}"
    r"|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*)"
)
_PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
_URL_CREDS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^\s:/@]+:)([^\s@/]+)(@)")
_AUTH_HEADER = re.compile(r"(?i)(authorization:\s*(?:basic|bearer)\s+)(\S+)")


def _mask(value: str) -> str:
    return f"{value[:4]}…[redacted]" if len(value) > 12 else "[redacted]"


def _is_code(value: str) -> bool:
    return bool(re.match(r"(?:process\.env|import\.meta|os\.|req\.|request\.|config\.|settings\.|\$\{|\$[A-Za-z_]|<|(?:await|new)$|[A-Za-z_][\w.]*\()", value))


def redact(text: str) -> str:
    """Remove credentials from evidence before it is stored, displayed, reported or sent to an AI provider."""
    text = _PEM.sub("[private key redacted]", text or "")
    text = _KNOWN.sub(lambda m: _mask(m[1]), text)
    text = _URL_CREDS.sub(r"\1[redacted]\3", text)
    text = _AUTH_HEADER.sub(r"\1[redacted]", text)
    return _SECRET_VALUE.sub(
        lambda m: m[0] if "[redacted]" in m[2] or "…" in m[2] or _is_code(m[2]) else m[1] + _mask(m[2]), text
    )
