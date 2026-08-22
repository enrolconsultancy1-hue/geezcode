"""Security primitives: password hashing, secret encryption, session tokens, rate limiting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from . import config

# Session lifetime (seconds) — 30 days.
SESSION_TTL = 60 * 60 * 24 * 30
SESSION_COOKIE = "geez_session"

# PBKDF2 hardening for local password hashing.
_PBKDF2_ITERATIONS = 600_000

# In-memory rate limiter (auth brute-force guard).
_rate_buckets: dict[str, list[float]] = {}
_rate_lock = threading.Lock()
RATE_LIMIT_COUNT = 10
RATE_LIMIT_WINDOW = 60.0


# ═══════════════════════════════════════════════════════════════
# Secrets / encryption key
# ═══════════════════════════════════════════════════════════════

_secret_key: Optional[bytes] = None
_secret_lock = threading.Lock()


def _raw_key() -> bytes:
    """Load (or create) the persisted 32-byte signing key from data/.secret.key."""
    global _secret_key
    if _secret_key is not None:
        return _secret_key
    with _secret_lock:
        if _secret_key is None:
            key_file = config.DATA_DIR / ".secret.key"
            if key_file.exists():
                raw = key_file.read_bytes()
            else:
                raw = secrets.token_bytes(32)
                key_file.parent.mkdir(parents=True, exist_ok=True)
                key_file.write_bytes(raw)
            _secret_key = raw
        return _secret_key


def _fernet() -> Fernet:
    """Return a Fernet cipher keyed by the app secret persisted under data/."""
    return Fernet(base64.urlsafe_b64encode(_raw_key()))


def encrypt_secret(value: str) -> str:
    if not value:
        return ""
    return "enc:" + _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    if not value.startswith("enc:"):
        return value  # legacy plaintext value
    try:
        return _fernet().decrypt(value[4:].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        return ""


# ═══════════════════════════════════════════════════════════════
# Password hashing (PBKDF2-HMAC-SHA256 with per-user random salt)
# ═══════════════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    """Verify a password against a stored hash. Supports PBKDF2 and legacy plain SHA-256."""
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _scheme, iterations, salt_b64, dk_b64 = stored.split("$", 3)
            salt = base64.b64decode(salt_b64)
            dk = base64.b64decode(dk_b64)
            calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
            return hmac.compare_digest(calc, dk)
        except (ValueError, TypeError):
            return False
    # Legacy plain SHA-256 (unsalted). Verified for migration; upgraded on next login.
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def is_legacy_hash(stored: str) -> bool:
    return bool(stored) and not stored.startswith("pbkdf2_sha256$")


# ═══════════════════════════════════════════════════════════════
# Session tokens (HMAC-signed, cookie-validated, revocable)
# ═══════════════════════════════════════════════════════════════

_revoked_sessions: set[str] = set()
_revoked_lock = threading.Lock()


def create_session(user_id: str) -> str:
    """Create an HMAC-signed session token embedding user_id and an expiry timestamp."""
    expires = int(time.time()) + SESSION_TTL
    payload = f"{user_id}.{expires}"
    sig = hmac.new(_raw_key(), payload.encode(), hashlib.sha256).hexdigest()
    token = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=") + "." + sig
    return token


def verify_session(token: str) -> Optional[str]:
    """Return user_id if the token is valid and unexpired, else None."""
    if not token:
        return None
    with _revoked_lock:
        if token in _revoked_sessions:
            return None
    try:
        payload_b64, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)).decode()
        user_id, expires = payload.rsplit(".", 1)
    except (ValueError, TypeError):
        return None
    expected = hmac.new(_raw_key(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        return None
    if int(expires) < time.time():
        return None
    return user_id


def revoke_session(token: str) -> None:
    if not token:
        return
    with _revoked_lock:
        _revoked_sessions.add(token)


# ═══════════════════════════════════════════════════════════════
# Rate limiting
# ═══════════════════════════════════════════════════════════════

def rate_limit_hit(key: str) -> bool:
    """Record a request under `key`; return True if the caller is now over the limit."""
    now = time.monotonic()
    with _rate_lock:
        bucket = _rate_buckets.setdefault(key, [])
        bucket[:] = [t for t in bucket if now - t < RATE_LIMIT_WINDOW]
        bucket.append(now)
        return len(bucket) > RATE_LIMIT_COUNT


def reset_rate_limits() -> None:
    with _rate_lock:
        _rate_buckets.clear()
