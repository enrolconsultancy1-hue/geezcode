import os
from pathlib import Path

APP_DIR = Path(os.environ.get("GEEZCODE_HOME", Path(__file__).resolve().parent.parent))
DATA_DIR = APP_DIR / "data"
WORKSPACE_DIR = APP_DIR / "workspace"
FRONTEND_DIST = APP_DIR / "frontend" / "dist"

DATA_DIR.mkdir(parents=True, exist_ok=True)
WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = DATA_DIR / "settings.json"
PROJECTS_DIR = DATA_DIR / "projects"
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

VERSION = "0.1.0"
BRAND_NAME = "geezcodE"
BRAND_TAGLINE = "Architect · Build · Ship"

# The IDE executes arbitrary shell commands on the host machine by design (integrated
# terminal, quality engine). It therefore binds to loopback and REJECTS non-local
# requests unless the operator explicitly opts in with GEEZCODE_EXPOSED=1 — and even
# then it should sit behind an authenticating reverse proxy.
ALLOW_REMOTE = os.environ.get("GEEZCODE_EXPOSED", "").strip() == "1"

DEFAULT_SETTINGS = {
    "provider": {
        "active_profile": "openrouter",
        "profiles": [
            {
                "id": "openrouter",
                "label": "OpenRouter",
                "kind": "openai",
                "base_url": "https://openrouter.ai/api/v1",
                "model": "anthropic/claude-sonnet-4.5",
                "api_key": "",
                "max_tokens": 16000,
                "temperature": 0.3,
                "architect_model": "anthropic/claude-sonnet-4.5",
                "builder_model": "anthropic/claude-sonnet-4.5",
            },
            {
                "id": "openai",
                "label": "OpenAI",
                "kind": "openai",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o",
                "api_key": "",
                "max_tokens": 16000,
                "temperature": 0.3,
                "architect_model": "gpt-4o",
                "builder_model": "gpt-4o",
            },
            {
                "id": "anthropic",
                "label": "Anthropic",
                "kind": "anthropic",
                "base_url": "https://api.anthropic.com",
                "model": "claude-sonnet-4-5",
                "api_key": "",
                "max_tokens": 16000,
                "temperature": 0.3,
                "architect_model": "claude-sonnet-4-5",
                "builder_model": "claude-sonnet-4-5",
            },
            {
                "id": "google",
                "label": "Google Gemini",
                "kind": "google",
                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                "model": "gemini-3.1-pro-preview",
                "api_key": "",
                "max_tokens": 16000,
                "temperature": 0.3,
                "architect_model": "gemini-3.1-pro-preview",
                "builder_model": "gemini-3.1-pro-preview",
            },
            {
                "id": "ollama",
                "label": "Ollama (Local)",
                "kind": "openai",
                "base_url": "http://localhost:11434/v1",
                "model": "qwen2.5-coder:32b",
                "api_key": "ollama",
                "max_tokens": 8192,
                "temperature": 0.3,
                "architect_model": "qwen2.5-coder:32b",
                "builder_model": "qwen2.5-coder:32b",
            },
        ],
    },
    "workspace": {
        "default_root": str(APP_DIR / "workspace"),
    },
}


def slugify(name: str) -> str:
    out = "".join(c if c.isalnum() or c in "-_" else "-" for c in name.strip().lower())
    out = "-".join([p for p in out.split("-") if p])
    return out or "project"


def user_projects_dir(user_id: str) -> Path:
    """Return user-scoped projects directory: data/users/{user_id}/projects/"""
    return APP_DIR / "data" / "users" / user_id / "projects"


def user_workspace_dir(user_id: str, slug: str = "default") -> Path:
    """Return user-scoped workspace directory: data/users/{user_id}/workspace/{slug}/"""
    return APP_DIR / "data" / "users" / user_id / "workspace" / slug


def user_settings_dir(user_id: str) -> Path:
    """Return user settings file: data/users/{user_id}/settings.json"""
    return APP_DIR / "data" / "users" / user_id / "settings.json"
