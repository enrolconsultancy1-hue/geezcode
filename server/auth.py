import contextvars
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, Response

from . import config, security

USERS_DIR = config.DATA_DIR / "users"
USERS_DIR.mkdir(parents=True, exist_ok=True)

GITHUB_CLIENT_ID = os.environ.get("GITHUB_CLIENT_ID", "")
GITHUB_CLIENT_SECRET = os.environ.get("GITHUB_CLIENT_SECRET", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")

# Per-request user context. Set by an HTTP middleware / WS handshake from the
# session cookie, so concurrent users never share state.
_current_user: contextvars.ContextVar[Optional[Dict[str, Any]]] = contextvars.ContextVar(
    "geezcode_current_user", default=None
)

# ═══════════════════════════════════════════════════════════════
# User Model (JSON file-based)
# ═══════════════════════════════════════════════════════════════

def _user_path(user_id: str) -> Path:
    return USERS_DIR / f"{user_id}.json"


def _load_user(user_id: str) -> Optional[Dict[str, Any]]:
    p = _user_path(user_id)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _save_user(user: Dict[str, Any]) -> None:
    p = _user_path(user["id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(user, indent=2, ensure_ascii=False), encoding="utf-8")


def _gen_id() -> str:
    return str(uuid.uuid4())


def _hash_password(password: str) -> str:
    return security.hash_password(password)


def _verify_password(password: str, hash_val: str) -> bool:
    return security.verify_password(password, hash_val)


# ═══════════════════════════════════════════════════════════════
# Auth Routes
# ═══════════════════════════════════════════════════════════════

# Signup
def do_signup(email: str, password: str, display_name: str = "User") -> Optional[Dict[str, Any]]:
    # Check if user exists
    users = _list_users()
    for u in users:
        if u.get("email") == email:
            return None  # Email already taken

    user_id = _gen_id()
    user = {
        "id": user_id,
        "email": email,
        "password_hash": _hash_password(password),
        "display_name": display_name,
        "avatar": "",
        "settings": {
            "theme": "light",
            "sidebar_collapsed": False,
            "ai_provider": "openrouter",
            "google_client_id": "",
            "google_client_secret": "",
            "github_client_id": "",
            "github_client_secret": ""
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    _save_user(user)
    return user


def do_login(email: str, password: str) -> Optional[Dict[str, Any]]:
    users = _list_users()
    for u in users:
        if u.get("email") == email and _verify_password(password, u.get("password_hash", "")):
            # Upgrade legacy plain-SHA-256 hashes to PBKDF2 on successful login.
            if security.is_legacy_hash(u.get("password_hash", "")):
                u["password_hash"] = _hash_password(password)
            u["updated_at"] = datetime.now(timezone.utc).isoformat()
            _save_user(u)
            return u
    return None


def do_logout(user_id: str) -> None:
    # In a real app, invalidate session
    pass


def _list_users() -> List[Dict[str, Any]]:
    users = []
    for p in USERS_DIR.glob("*.json"):
        try:
            u = json.loads(p.read_text(encoding="utf-8"))
            users.append(u)
        except Exception:
            pass
    return users


def get_current_user(user_id: str) -> Optional[Dict[str, Any]]:
    return _load_user(user_id)


def list_users() -> List[Dict[str, Any]]:
    return _list_users()


# ═══════════════════════════════════════════════════════════════
# Google OAuth
# ═══════════════════════════════════════════════════════════════

def get_google_oauth_url(state: str = "") -> str:
    """Get Google OAuth authorization URL"""
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": "http://127.0.0.1:8000/api/auth/google/callback",
        "response_type": "code",
        "scope": "profile email",
        "state": state or uuid.uuid4().hex
    }
    base_url = "https://accounts.google.com/oauth2/v2/auth"
    import urllib.parse
    return f"{base_url}?{urllib.parse.urlencode(params)}"


def exchange_google_code(code: str) -> Optional[Dict[str, Any]]:
    """Exchange Google auth code for user info"""
    import json
    import urllib.request

    token_params = {
        "code": code,
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "redirect_uri": "http://127.0.0.1:8000/api/auth/google/callback",
        "grant_type": "authorization_code"
    }

    data = urllib.parse.urlencode(token_params).encode()
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_data = json.loads(resp.read().decode())
    except Exception:
        return None

    access_token = token_data.get("access_token")
    if not access_token:
        return None

    # Get user info with access token
    user_info_req = urllib.request.Request(
        "https://www.googleapis.com/oauth2/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"}
    )

    try:
        with urllib.request.urlopen(user_info_req, timeout=10) as resp:
            user_info = json.loads(resp.read().decode())
    except Exception:
        return None

    return {
        "id": user_info.get("id"),
        "email": user_info.get("email"),
        "name": user_info.get("name"),
        "picture": user_info.get("picture"),
        "oauth_provider": "google"
    }


# ═══════════════════════════════════════════════════════════════
# GitHub OAuth
# ═══════════════════════════════════════════════════════════════

def get_github_oauth_url(state: str = "") -> str:
    """Get GitHub OAuth authorization URL"""
    params = {
        "client_id": GITHUB_CLIENT_ID,
        "redirect_uri": "http://127.0.0.1:8000/api/auth/github/callback",
        "scope": "read:user user:email",
        "state": state or uuid.uuid4().hex
    }
    base_url = "https://github.com/login/oauth/authorize"
    import urllib.parse
    return f"{base_url}?{urllib.parse.urlencode(params)}"


def exchange_github_code(code: str) -> Optional[Dict[str, Any]]:
    """Exchange GitHub auth code for user info"""
    import json
    import urllib.request

    token_params = {
        "client_id": GITHUB_CLIENT_ID,
        "client_secret": GITHUB_CLIENT_SECRET,
        "code": code,
        "redirect_uri": "http://127.0.0.1:8000/api/auth/github/callback"
    }

    data = urllib.parse.urlencode(token_params).encode()
    req = urllib.request.Request(
        "https://github.com/login/oauth/access_token",
        data=data,
        headers={"Accept": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_data = json.loads(resp.read().decode())
    except Exception:
        return None

    access_token = token_data.get("access_token")
    if not access_token:
        return None

    # Get user info
    user_info_req = urllib.request.Request(
        "https://api.github.com/user",
        headers={"Authorization": f"token {access_token}"}
    )

    try:
        with urllib.request.urlopen(user_info_req, timeout=10) as resp:
            user_info = json.loads(resp.read().decode())
    except Exception:
        return None

    # Get email if available
    emails_req = urllib.request.Request(
        "https://api.github.com/user/emails",
        headers={"Authorization": f"token {access_token}"}
    )
    emails = []
    try:
        with urllib.request.urlopen(emails_req, timeout=10) as resp:
            emails = json.loads(resp.read().decode())
    except Exception:
        pass

    primary_email = None
    for e in emails:
        if e.get("primary"):
            primary_email = e.get("email")
            break

    return {
        "id": user_info.get("id"),
        "email": primary_email or user_info.get("email"),
        "name": user_info.get("name"),
        "avatar": user_info.get("avatar_url"),
        "blog": user_info.get("blog"),
        "bio": user_info.get("bio"),
        "html_url": user_info.get("html_url"),
        "oauth_provider": "github"
    }


# ═══════════════════════════════════════════════════════════════
# OAuth Callback & Session Management
# ═══════════════════════════════════════════════════════════════

# Per-request session: the active user is resolved from the signed cookie by an
# HTTP middleware (or at WS handshake time), stored in a ContextVar, and read
# back inside request handlers. No process-global mutable state.


def set_active_user(user: Dict[str, Any] | None) -> None:
    _current_user.set(user)


def get_active_user() -> Optional[Dict[str, Any]]:
    return _current_user.get()


def resolve_user_from_request(request) -> Optional[Dict[str, Any]]:
    """Parse the session cookie from a request and set the per-request user."""
    token = request.cookies.get(security.SESSION_COOKIE)
    user = resolve_user_from_token(token)
    set_active_user(user)
    return user


def resolve_user_from_token(token: str | None) -> Optional[Dict[str, Any]]:
    user_id = security.verify_session(token) if token else None
    if not user_id:
        return None
    return _load_user(user_id)


def issue_session(user: Dict[str, Any], response: Response) -> str:
    """Attach a signed session cookie for `user` to the HTTP response."""
    token = security.create_session(user["id"])
    response.set_cookie(
        security.SESSION_COOKIE,
        token,
        max_age=security.SESSION_TTL,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return token


def clear_session(response: Response) -> None:
    response.delete_cookie(security.SESSION_COOKIE, path="/")


def login_user(user: Dict[str, Any], response: Response | None = None) -> str:
    """Persist last_login, mint a session, and (if a response is given) set the cookie."""
    user["last_login"] = datetime.now(timezone.utc).isoformat()
    _save_user(user)
    set_active_user(user)
    token = security.create_session(user["id"])
    if response is not None:
        response.set_cookie(
            security.SESSION_COOKIE,
            token,
            max_age=security.SESSION_TTL,
            httponly=True,
            samesite="lax",
            path="/",
        )
    return token


def logout_user(token: str | None, response: Response) -> None:
    if token:
        security.revoke_session(token)
    set_active_user(None)
    response.delete_cookie(security.SESSION_COOKIE, path="/")


# ═══════════════════════════════════════════════════════════════
# Route Handlers (for integration into main.py)
# ═══════════════════════════════════════════════════════════════

# These are standalone handler functions that can be integrated into the FastAPI app

def register_auth_routes(app, prefix="/api/auth"):
    """Register all auth routes to the FastAPI app"""

    async def _parse_auth_payload(request: Request):
        content_type = request.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                data = await request.json()
                return data.get("email"), data.get("password"), data.get("display_name", "User")
            except Exception:
                pass
        try:
            form = await request.form()
            return form.get("email"), form.get("password"), form.get("display_name", "User")
        except Exception:
            return None, None, None

    @app.post(f"{prefix}/signup")
    async def signup(
        request: Request,
        response: Response,
    ):
        try:
            email, password, display_name = await _parse_auth_payload(request)
            if security.rate_limit_hit(f"auth:signup:{request.client.host if request.client else 'anon'}"):
                raise HTTPException(429, "Too many signup attempts — slow down and try again.")
            if not email or not password:
                raise HTTPException(400, "Email and password required")
            if len(password) < 8:
                raise HTTPException(400, "Password must be at least 8 characters")

            user = do_signup(email, password, display_name or "User")
            if not user:
                raise HTTPException(400, "Email already registered")

            login_user(user, response)
            return {"ok": True, "user": {k: v for k, v in user.items() if k != "password_hash"}}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(500, str(e)) from e

    @app.post(f"{prefix}/login")
    async def login(
        request: Request,
        response: Response,
    ):
        try:
            email, password, _ = await _parse_auth_payload(request)
            if security.rate_limit_hit(f"auth:login:{request.client.host if request.client else 'anon'}"):
                raise HTTPException(429, "Too many login attempts — slow down and try again.")
            if not email or not password:
                raise HTTPException(400, "Email and password required")

            user = do_login(email, password)
            if not user:
                raise HTTPException(400, "Invalid credentials")

            login_user(user, response)
            return {"ok": True, "user": {k: v for k, v in user.items() if k != "password_hash"}}
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(500, str(e)) from e

    @app.post(f"{prefix}/logout")
    async def logout(request: Request, response: Response):
        token = request.cookies.get(security.SESSION_COOKIE)
        logout_user(token, response)
        return {"ok": True}

    @app.get(f"{prefix}/me")
    async def me():
        user = get_active_user()
        if not user:
            raise HTTPException(401, "Not authenticated")
        return {"ok": True, "user": {k: v for k, v in user.items() if k != "password_hash"}}

    @app.get(f"{prefix}/google/login")
    async def google_login():
        url = get_google_oauth_url()
        return {"ok": True, "auth_url": url}

    @app.get(f"{prefix}/google/callback")
    async def google_callback(request: Request, response: Response):
        code = request.query_params.get("code")
        if not code:
            raise HTTPException(400, "Missing code parameter")

        user = exchange_google_code(code)
        if not user:
            raise HTTPException(400, "Google auth failed")

        # Check if user exists, if not create
        users = _list_users()
        existing = next((u for u in users if u.get("email") == user.get("email")), None)

        if not existing:
            user["id"] = str(uuid.uuid4())
            user["password_hash"] = ""  # No password for OAuth-only users
            user["settings"] = {
                "theme": "light",
                "sidebar_collapsed": False,
                "ai_provider": "google",
                "google_client_id": GOOGLE_CLIENT_ID,
                "google_client_secret": GOOGLE_CLIENT_SECRET,
                "github_client_id": "",
                "github_client_secret": ""
            }
            _save_user(user)
            login_user(user, response)
        else:
            login_user(existing, response)

        return {"ok": True, "user": {k: v for k, v in existing or user.items() if k != "password_hash"}}

    @app.get(f"{prefix}/github/login")
    async def github_login():
        url = get_github_oauth_url()
        return {"ok": True, "auth_url": url}

    @app.get(f"{prefix}/github/callback")
    async def github_callback(request: Request, response: Response):
        code = request.query_params.get("code")
        if not code:
            raise HTTPException(400, "Missing code parameter")

        user = exchange_github_code(code)
        if not user:
            raise HTTPException(400, "GitHub auth failed")

        # Check if user exists
        users = _list_users()
        existing = next((u for u in users if u.get("email") == user.get("email")), None)

        if not existing:
            # Create new user
            user_data = {
                "id": str(uuid.uuid4()),
                "email": user.get("email"),
                "password_hash": "",  # No password for OAuth-only
                "display_name": user.get("name") or "GitHub User",
                "avatar": user.get("avatar"),
                "oauth_provider": "github",
                "settings": {
                    "theme": "light",
                    "sidebar_collapsed": False,
                    "ai_provider": "github",
                    "google_client_id": "",
                    "google_client_secret": "",
                    "github_client_id": GITHUB_CLIENT_ID,
                    "github_client_secret": GITHUB_CLIENT_SECRET
                }
            }
            _save_user(user_data)
            login_user(user_data, response)
        else:
            login_user(existing, response)

        return {"ok": True, "user": {k: v for k, v in existing or user_data.items() if k != "password_hash"}}


# ═══════════════════════════════════════════════════════════════
# Export for main.py integration
# ═══════════════════════════════════════════════════════════════

__all__ = [
    "do_signup", "do_login", "do_logout", "_list_users", "get_current_user",
    "list_users",
    "get_google_oauth_url", "exchange_google_code",
    "get_github_oauth_url", "exchange_github_code",
    "set_active_user", "get_active_user", "login_user", "logout_user",
    "resolve_user_from_request", "resolve_user_from_token",
    "issue_session", "clear_session",
    "register_auth_routes"
]
