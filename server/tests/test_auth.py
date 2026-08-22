from fastapi.testclient import TestClient

from server import security
from server.main import app

client = TestClient(app)


def _signup(email="auth-user@test.dev"):
    return client.post("/api/auth/signup", data={"email": email, "password": "password123", "display_name": "Tester"})


def test_signup_sets_session_cookie():
    r = _signup()
    assert r.status_code == 200
    cookie = r.cookies.get(security.SESSION_COOKIE)
    assert cookie
    assert security.verify_session(cookie)


def test_me_returns_logged_in_user():
    _signup()
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "auth-user@test.dev"


def test_logout_revokes_session():
    _signup()
    cookie = client.cookies.get(security.SESSION_COOKIE)
    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert security.verify_session(cookie) is None
    assert client.get("/api/auth/me").status_code == 401


def test_login_wrong_password_rejected():
    _signup()
    r = client.post("/api/auth/login", data={"email": "auth-user@test.dev", "password": "wrongpass99"})
    assert r.status_code == 400


def test_login_success():
    _signup()
    r = client.post("/api/auth/login", data={"email": "auth-user@test.dev", "password": "password123"})
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_short_password_rejected():
    r = client.post("/api/auth/signup", data={"email": "short@test.dev", "password": "short", "display_name": "S"})
    assert r.status_code == 400


def test_login_rate_limited():
    security.reset_rate_limits()
    for _ in range(security.RATE_LIMIT_COUNT + 1):
        client.post("/api/auth/login", data={"email": "nobody@test.dev", "password": "password123"})
    r = client.post("/api/auth/login", data={"email": "nobody@test.dev", "password": "password123"})
    assert r.status_code == 429
    security.reset_rate_limits()


def test_user_scoped_projects_via_session():
    # anonymous project list is empty for this fresh test home
    _signup("scope@test.dev")
    client.post("/api/projects", json={"name": "Mine", "businessIdea": {"projectName": "Mine"}})
    mine = client.get("/api/projects").json()["projects"]
    assert any(p["name"] == "Mine" for p in mine)
    client.post("/api/auth/logout")
    anon = client.get("/api/projects").json()["projects"]
    assert not any(p["name"] == "Mine" for p in anon)


def test_saving_settings_does_not_clobber_user_record():
    _signup("keep@test.dev")
    profiles = [
        {
            "id": "openrouter",
            "label": "OR",
            "kind": "openai",
            "base_url": "https://openrouter.ai/api/v1",
            "model": "m",
            "api_key": "sk-live-secret-999",
            "max_tokens": 16000,
            "temperature": 0.3,
        }
    ]
    r = client.post("/api/settings", json={"active_profile": "openrouter", "profiles": profiles})
    assert r.status_code == 200
    # user record must still be a full user (id/email present), not overwritten by settings
    users = client.get("/api/auth/me").json()["user"]
    assert users["email"] == "keep@test.dev"
    assert users["id"]
    # settings key encrypted at rest in a SEPARATE file
    from server import auth
    me = client.get("/api/auth/me").json()["user"]
    settings_file = auth.USERS_DIR / me["id"] / "settings.json"
    assert settings_file.exists()
    raw = settings_file.read_text(encoding="utf-8")
    assert "enc:" in raw
    assert "sk-live-secret-999" not in raw
    assert "password_hash" not in raw
