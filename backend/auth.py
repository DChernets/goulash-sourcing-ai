"""Authentication, password hashing, session tokens, throttle, and CSRF helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from urllib.parse import urlparse

from fastapi import Request

SESSION_COOKIE = "goulash_session"

# scrypt (N=2^14, r=8, p=1): stdlib-only, ~50ms verification, resistant to brute force
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 128
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,31}$")


def normalize_username(raw: str) -> str:
    """Validate and normalize a lowercase username."""
    username = (raw or "").strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise ValueError("Логин: 2-32 символа (латинские буквы, цифры, точка, _ или -)")
    return username


def validate_password(password: str) -> str:
    """Validate password length constraints."""
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"Пароль должен быть не короче {MIN_PASSWORD_LEN} символов")
    if len(password) > MAX_PASSWORD_LEN:
        raise ValueError(f"Пароль не длиннее {MAX_PASSWORD_LEN} символов")
    return password


def hash_password(password: str) -> str:
    """Hash a password using scrypt and random 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N,
        _SCRYPT_R,
        _SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    """Verify password against stored scrypt hash in constant time."""
    try:
        algo, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


# Dummy hash ensures unknown-username checks take the same CPU time as known accounts
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def generate_password() -> str:
    """Generate a random strong initial password."""
    return secrets.token_urlsafe(12)


def new_session_token() -> str:
    """Generate a high-entropy opaque session token."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Hash opaque session token with SHA-256 before DB storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_secure_request(request: Request, cookie_secure_flag: bool = False) -> bool:
    """Detect HTTPS both directly and behind reverse proxy headers."""
    if cookie_secure_flag or request.url.scheme == "https":
        return True
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https"


def same_origin_ok(request: Request) -> bool:
    """Verify browser Origin matches Host / X-Forwarded-Host on mutating requests."""
    origin = request.headers.get("origin")
    if origin is None:
        return True
    target_host = (
        (request.headers.get("x-forwarded-host") or request.headers.get("host") or "")
        .split(",")[0]
        .strip()
        .lower()
    )
    origin_netloc = urlparse(origin).netloc.lower()
    if not origin_netloc or not target_host:
        return False
    return origin_netloc == target_host


class LoginThrottle:
    """Rate-limit failed login attempts per IP/username window."""

    MAX_TRACKED_KEYS = 10_000

    def __init__(self, max_failures: int = 5, window_sec: int = 15 * 60) -> None:
        self._max = max_failures
        self._window = window_sec
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        items = [t for t in self._failures.get(key, []) if now - t < self._window]
        if items:
            self._failures[key] = items
        else:
            self._failures.pop(key, None)
        return items

    def _prune_stale(self, now: float) -> None:
        """Drop keys whose newest failure is outside the window (bounds memory)."""
        if len(self._failures) <= self.MAX_TRACKED_KEYS:
            return
        stale = [
            k
            for k, ts in self._failures.items()
            if not ts or now - ts[-1] >= self._window
        ]
        for k in stale:
            self._failures.pop(k, None)

    def is_blocked(self, *keys: str) -> bool:
        """Return True if any key exceeded max_failures within window_sec."""
        now = time.monotonic()
        with self._lock:
            return any(len(self._recent(k, now)) >= self._max for k in keys)

    def register_failure(self, *keys: str) -> None:
        """Record a failed login attempt for given keys."""
        now = time.monotonic()
        with self._lock:
            self._prune_stale(now)
            for k in keys:
                self._failures.setdefault(k, []).append(now)

    def reset(self, *keys: str) -> None:
        """Clear recorded failures after a successful login."""
        with self._lock:
            for k in keys:
                self._failures.pop(k, None)
