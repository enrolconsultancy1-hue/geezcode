import base64

from server import security


def test_hash_password_roundtrip():
    h = security.hash_password("correct horse battery staple")
    assert h.startswith("pbkdf2_sha256$")
    assert security.verify_password("correct horse battery staple", h)
    assert not security.verify_password("wrong", h)


def test_legacy_sha256_hash_still_verifies():
    legacy = base64.b64encode(__import__("hashlib").sha256(b"pass1234").digest()).decode()
    # legacy format is hex sha256 as stored by the old code
    import hashlib
    legacy = hashlib.sha256(b"pass1234").hexdigest()
    assert security.is_legacy_hash(legacy)
    assert security.verify_password("pass1234", legacy)
    assert not security.verify_password("nope", legacy)


def test_encrypt_secret_roundtrip_and_prefix():
    enc = security.encrypt_secret("sk-live-abc123")
    assert enc.startswith("enc:")
    assert "sk-live-abc123" not in enc
    assert security.decrypt_secret(enc) == "sk-live-abc123"
    assert security.decrypt_secret("") == ""
    # legacy plaintext passes through
    assert security.decrypt_secret("sk-plain") == "sk-plain"
    # tampered token does not decrypt to the original
    assert security.decrypt_secret("enc:garbage") == ""


def test_session_token_roundtrip_and_tamper():
    token = security.create_session("user-1")
    assert security.verify_session(token) == "user-1"
    assert security.verify_session(token + "x") is None
    assert security.verify_session("garbage") is None
    assert security.verify_session("") is None


def test_session_revocation():
    token = security.create_session("user-2")
    assert security.verify_session(token) == "user-2"
    security.revoke_session(token)
    assert security.verify_session(token) is None


def test_rate_limit_blocks_over_limit():
    security.reset_rate_limits()
    allowed = []
    for _ in range(security.RATE_LIMIT_COUNT):
        allowed.append(security.rate_limit_hit("test-key"))
    # first N are under/at limit -> returns False (not blocked)
    assert not any(allowed)
    # next one is over the limit
    assert security.rate_limit_hit("test-key") is True
    security.reset_rate_limits()
    assert not security.rate_limit_hit("test-key")
