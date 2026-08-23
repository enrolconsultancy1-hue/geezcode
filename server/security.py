"""Security primitives: password hashing, secret encryption, session tokens, rate limiting."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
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
    """Load (or create) the 32-byte master key.

    Priority: GEEZCODE_SECRET_KEY env var (hex or base64, 32 bytes) so the key can
    live in a secret manager / OS credential store; otherwise a persisted random
    key at data/.secret.key (created on first use)."""
    global _secret_key
    if _secret_key is not None:
        return _secret_key
    with _secret_lock:
        if _secret_key is None:
            env_key = (os.environ.get("GEEZCODE_SECRET_KEY") or "").strip()
            raw = None
            if env_key:
                raw = _decode_key(env_key)
                if raw is None:
                    raise ValueError(
                        "GEEZCODE_SECRET_KEY is set but not a valid 32-byte hex/base64 key."
                    )
            if raw is None:
                key_file = config.DATA_DIR / ".secret.key"
                if key_file.exists():
                    raw = key_file.read_bytes()
                else:
                    raw = secrets.token_bytes(32)
                    key_file.parent.mkdir(parents=True, exist_ok=True)
                    key_file.write_bytes(raw)
            _secret_key = raw
        return _secret_key


def _decode_key(value: str) -> Optional[bytes]:
    """Accept 64-char hex or base64-encoded 32-byte keys."""
    try:
        if len(value) == 64:
            return bytes.fromhex(value)
        decoded = base64.b64decode(value, validate=True)
        return decoded if len(decoded) == 32 else None
    except (ValueError, binascii.Error):
        return None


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
# Revocations are persisted to data/revoked_sessions.json so a
# logged-out cookie stays invalid across server restarts.
# ═══════════════════════════════════════════════════════════════

_revoked_sessions: Optional[dict[str, int]] = None  # token -> expires epoch
_revoked_lock = threading.Lock()


def _revoked_file() -> Path:
    return config.DATA_DIR / "revoked_sessions.json"


def _load_revoked() -> dict[str, int]:
    global _revoked_sessions
    if _revoked_sessions is None:
        try:
            data = json.loads(_revoked_file().read_text(encoding="utf-8"))
            _revoked_sessions = {str(k): int(v) for k, v in data.items()}
        except Exception:
            _revoked_sessions = {}
    return _revoked_sessions


def _save_revoked(entries: dict[str, int]) -> None:
    """Prune expired entries, then persist atomically."""
    now = int(time.time())
    live = {t: exp for t, exp in entries.items() if exp > now}
    tmp = _revoked_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(live), encoding="utf-8")
    os.replace(tmp, _revoked_file())
    global _revoked_sessions
    _revoked_sessions = live


def create_session(user_id: str) -> str:
    """Create an HMAC-signed session token embedding user_id and an expiry timestamp."""
    expires = int(time.time()) + SESSION_TTL
    payload = f"{user_id}.{expires}"
    sig = hmac.new(_raw_key(), payload.encode(), hashlib.sha256).hexdigest()
    token = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=") + "." + sig
    return token


def verify_session(token: str) -> Optional[str]:
    """Return user_id if the token is valid, unexpired and not revoked."""
    if not token:
        return None
    with _revoked_lock:
        if token in _load_revoked():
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
    """Persistently invalidate a token until its natural expiry."""
    if not token:
        return
    expires = _token_expiry(token) or (int(time.time()) + SESSION_TTL)
    with _revoked_lock:
        entries = _load_revoked()
        entries[token] = expires
        _save_revoked(entries)


def reset_revocations() -> None:
    """Test helper: clear the in-memory revocation view (does not delete disk state)."""
    global _revoked_sessions
    with _revoked_lock:
        _revoked_sessions = None


def _token_expiry(token: str) -> Optional[int]:
    try:
        payload_b64, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)).decode()
        _user_id, expires = payload.rsplit(".", 1)
        return int(expires)
    except (ValueError, TypeError):
        return None


# ═══════════════════════════════════════════════════════════════
# Rate limiting
# ═══════════════════════════════════════════════════════════════

def rate_limit_hit(key: str, *, count: int = RATE_LIMIT_COUNT, window: float = RATE_LIMIT_WINDOW) -> bool:
    """Record a request under `key`; return True if the caller is now over the limit."""
    now = time.monotonic()
    with _rate_lock:
        bucket = _rate_buckets.setdefault(key, [])
        bucket[:] = [t for t in bucket if now - t < window]
        bucket.append(now)
        return len(bucket) > count


def reset_rate_limits() -> None:
    with _rate_lock:
        _rate_buckets.clear()
