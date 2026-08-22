from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import config, security
from .models import Project, Settings

_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


# ----- settings -----
def _decrypt_profile_keys(profiles: list[dict]) -> list[dict]:
    out = []
    for p in profiles:
        d = dict(p)
        if d.get("api_key"):
            d["api_key"] = security.decrypt_secret(d["api_key"])
        out.append(d)
    return out


def _encrypt_profile_keys(profiles: list[dict]) -> list[dict]:
    out = []
    for p in profiles:
        d = dict(p)
        if d.get("api_key"):
            d["api_key"] = security.encrypt_secret(d["api_key"])
        out.append(d)
    return out


def load_settings(user_id: str | None = None) -> Settings:
    with _lock:
        if user_id:
            data = _read_json(config.user_settings_dir(user_id), {})
        else:
            data = _read_json(config.SETTINGS_FILE, {})
        defaults = config.DEFAULT_SETTINGS.get("provider", {})
        merged = {
            "active_profile": data.get("active_profile", defaults.get("active_profile", "openrouter")),
            "profiles": _decrypt_profile_keys(data.get("profiles", defaults.get("profiles", []))),
            "autopilot": bool(data.get("autopilot", False)),
        }
        return Settings(**merged)


def save_settings(settings: Settings, user_id: str | None = None) -> Settings:
    with _lock:
        payload = settings.model_dump()
        payload["profiles"] = _encrypt_profile_keys(payload.get("profiles", []))
        if user_id:
            _write_json(config.user_settings_dir(user_id), payload)
        else:
            _write_json(config.SETTINGS_FILE, payload)
    return settings


def get_profile(profile_id: str | None = None) -> dict:
    s = load_settings()
    pid = profile_id or s.active_profile
    for p in s.profiles:
        if p.get("id") == pid:
            return p
    return s.profiles[0] if s.profiles else config.DEFAULT_SETTINGS["provider"]["profiles"][0]


# ----- projects -----
def project_path(slug: str, user_id: str | None = None) -> Path:
    if user_id:
        return config.user_projects_dir(user_id) / f"{slug}.json"
    return config.PROJECTS_DIR / f"{slug}.json"


def user_workspace_path(user_id: str, slug: str = "default") -> Path:
    return config.user_workspace_dir(user_id, slug)


def list_projects(user_id: str | None = None) -> list[dict]:
    with _lock:
        projects_dir = config.user_projects_dir(user_id) if user_id else config.PROJECTS_DIR
        out = []
        for f in sorted(sorted(projects_dir.glob("*.json"), reverse=True),
                        key=lambda p: _read_json(p, {}).get("updatedAt", ""), reverse=True):
            data = _read_json(f, None)
            if data:
                out.append(data)
        return out


def get_project(slug: str, user_id: str | None = None) -> Project | None:
    with _lock:
        data = _read_json(project_path(slug, user_id), None)
        if not data:
            return None
        return Project(**data)


def save_project(project: Project, user_id: str | None = None) -> Project:
    project.updatedAt = now()
    with _lock:
        _write_json(project_path(project.slug, user_id), project.model_dump())
    return project


def create_project(name: str, idea: dict | None = None, user_id: str | None = None) -> Project:
    slug = config.slugify(name)
    base = slug
    n = 2
    projects_dir = config.user_projects_dir(user_id) if user_id else config.PROJECTS_DIR
    while (projects_dir / f"{slug}.json").exists():
        slug = f"{base}-{n}"
        n += 1
    ws = config.user_workspace_dir(user_id if user_id else "default", slug)
    ws.mkdir(parents=True, exist_ok=True)
    from .models import BusinessIdea

    proj = Project(
        slug=slug,
        name=name,
        createdAt=now(),
        updatedAt=now(),
        workspacePath=str(ws),
        businessIdea=BusinessIdea(**idea) if idea else BusinessIdea(projectName=name),
    )
    return save_project(proj, user_id)


def delete_project(slug: str, user_id: str | None = None) -> None:
    with _lock:
        p = project_path(slug, user_id)
        if p.exists():
            p.unlink()
        ap = activity_path(slug, user_id)
        if ap.exists():
            ap.unlink()
        ws = config.user_workspace_dir(user_id or "default", slug)
        if ws.exists():
            shutil.rmtree(ws, ignore_errors=True)


def activity_path(slug: str, user_id: str | None = None) -> Path:
    if user_id:
        return config.user_projects_dir(user_id) / f"{slug}.activity.json"
    return config.PROJECTS_DIR / f"{slug}.activity.json"


def append_activity(slug: str, user_id: str | None, stage: str, kind: str, message: str, detail=None) -> None:
    # Persist a headline activity event so the UI can replay it after a reload.
    # Token streams and command output are skipped (bulky + high-frequency); the
    # diff is length-capped and prior file content is dropped to keep the log light.
    if kind in ("token", "cmd_out"):
        return
    d = dict(detail) if detail else {}
    d.pop("old", None)
    diff = d.get("diff")
    if isinstance(diff, str) and len(diff) > 6000:
        d["diff"] = diff[:6000] + "... (truncated)"
    event = {"stage": stage, "kind": kind, "message": message, "detail": d, "at": now()}
    with _lock:
        data = _read_json(activity_path(slug, user_id), [])
        data.append(event)
        if len(data) > 300:
            data = data[-300:]
        _write_json(activity_path(slug, user_id), data)


def get_activity(slug: str, user_id: str | None = None) -> list[dict]:
    return _read_json(activity_path(slug, user_id), [])


def clear_activity(slug: str, user_id: str | None = None) -> None:
    p = activity_path(slug, user_id)
    with _lock:
        if p.exists():
            p.unlink()


def update_pipeline(slug: str, stage: str, status: str, detail=None, user_id: str | None = None) -> Project | None:
    proj = get_project(slug, user_id)
    if not proj:
        return None
    proj.pipeline[stage] = {
        "status": status,
        "updatedAt": now(),
        "detail": detail,
    }
    proj.status = _overall_status(proj.pipeline)
    return save_project(proj, user_id)


def _overall_status(pipeline: dict) -> str:
    if not pipeline:
        return "idea"
    if any(v.get("status") == "running" for v in pipeline.values()):
        return "building"
    if any(v.get("status") == "failed" for v in pipeline.values()):
        return "failed"
    gate = pipeline.get("gate")
    if gate and gate.get("status") == "passed":
        return "ready"
    if pipeline:
        return "building"
    return "idea"


def reconcile_stale_pipelines() -> int:
    """Mark pipelines left in 'running' by a previous process as interrupted.

    Called at server startup so a restart never leaves projects stuck in
    'building' forever. Returns the number of projects reconciled."""
    fixed = 0
    for user_dir in (config.DATA_DIR / "users").iterdir() if (config.DATA_DIR / "users").exists() else []:
        if not user_dir.is_dir():
            continue
        proj_dir = user_dir / "projects"
        if not proj_dir.exists():
            continue
        for f in proj_dir.glob("*.json"):
            data = _read_json(f, None)
            if not data or not data.get("pipeline"):
                continue
            changed = False
            for entry in data["pipeline"].values():
                if isinstance(entry, dict) and entry.get("status") == "running":
                    entry["status"] = "failed"
                    entry["updatedAt"] = now()
                    entry["detail"] = {
                        **(entry.get("detail") or {}),
                        "message": "Interrupted by server restart",
                    }
                    changed = True
            if changed:
                data["status"] = _overall_status(data["pipeline"])
                _write_json(f, data)
                fixed += 1
    return fixed
