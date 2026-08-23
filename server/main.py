from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, security, storage, workspace
from .config import ALLOW_REMOTE, BRAND_NAME, FRONTEND_DIST, VERSION
from .engines import orchestrator
from .logging_setup import setup_logging
from .models import (
    ActivityEvent,
    ArchitectPayload,
    BuildPayload,
    CreateProjectPayload,
    EntryPayload,
    FileWritePayload,
    PipelineEvent,
    RunCommandPayload,
    SettingsPayload,
    UpdateIdeaPayload,
)
from .providers import NoProviderError, Provider, ProviderError

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Reconcile pipelines left in 'running' by a previous process."""
    try:
        n = storage.reconcile_stale_pipelines()
        if n:
            logger.info("reconciled %d interrupted pipeline(s) from previous run", n)
    except Exception as e:
        logger.warning("pipeline reconciliation skipped: %s", e)
    if ALLOW_REMOTE:
        logger.warning(
            "GEEZCODE_EXPOSED=1 — the IDE is accepting remote connections. "
            "It executes shell commands on this host; put an authenticating proxy in front of it."
        )
    yield


app = FastAPI(title=f"{BRAND_NAME} API", version=VERSION, lifespan=lifespan)

# Same-origin app: the SPA is served by this server, so restrict CORS to the
# app itself (plus localhost) instead of "*". Credentials are cookies (sessions).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def loopback_guard(request, call_next):
    """The IDE executes arbitrary shell commands on the host by design (terminal,
    quality engine). Unless the operator sets GEEZCODE_EXPOSED=1, refuse anything
    that did not originate from this machine."""
    if not ALLOW_REMOTE:
        client_host = request.client.host if request.client else ""
        # TestClient uses "testclient" as its host; loopback names otherwise.
        if client_host not in ("127.0.0.1", "::1", "localhost", "testclient", "testserver"):
            logger.warning("rejected non-local request from %s", client_host)
            return JSONResponse(
                {"ok": False, "message": "geezcodE only accepts local connections. "
                 "Set GEEZCODE_EXPOSED=1 and use an authenticating proxy to expose it."},
                status_code=403,
            )
    response = await call_next(request)
    return response


@app.middleware("http")
async def auth_context(request, call_next):
    """Resolve the signed session cookie into the per-request user context."""
    auth.resolve_user_from_request(request)
    response = await call_next(request)
    return response


@app.middleware("http")
async def cache_control(request, call_next):
    """Prevent stale frontend caching: HTML is revalidated, hashed assets are immutable."""
    response = await call_next(request)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.url.path.startswith("/geezlogo"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path == "/" or request.url.path.startswith("/index.html"):
        response.headers["Cache-Control"] = "no-store"
    return response

# ════════════════════════════════════════════════════════════════
# Auth Routes
# ════════════════════════════════════════════════════════════════
auth.register_auth_routes(app)

# ---------- terminal state ----------
_active_terms: dict[int, subprocess.Popen] = {}

API_KEY_MASK = "••••••••"


def _uid() -> str:
    """Current user id (or 'anon') — rate-limit bucket key."""
    user = auth.get_active_user()
    return user["id"] if user else "anon"


def _mask_profiles(profiles: list[dict]) -> list[dict]:
    """Return provider profiles with api_key masked; never ships a live key."""
    out = []
    for p in profiles:
        d = dict(p)
        if d.get("api_key"):
            d["api_key"] = API_KEY_MASK
        out.append(d)
    return out


@app.get("/api/health")
async def health():
    return {"ok": True, "app": BRAND_NAME, "version": VERSION}


# ---------- settings ----------
@app.get("/api/settings")
async def get_settings():
    user = auth.get_active_user()
    s = storage.load_settings(user_id=user["id"] if user else None)
    masked = _mask_profiles(s.profiles)
    return {
        "settings": {**s.model_dump(), "profiles": masked},
        "profiles": masked,
        "active_profile": s.active_profile,
    }


@app.post("/api/settings")
async def post_settings(payload: SettingsPayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    s = storage.load_settings(user_id=user_id)
    existing = {p.get("id"): (p.get("api_key") or "") for p in s.profiles}
    if payload.profiles is not None:
        clean = []
        for p in payload.profiles:
            item = dict(p)
            key = item.get("api_key") or ""
            if not key or key == API_KEY_MASK or key.startswith("•"):
                item["api_key"] = existing.get(item.get("id"), "")
            clean.append(item)
        s.profiles = clean
    if payload.active_profile is not None:
        s.active_profile = payload.active_profile
    if payload.autopilot is not None:
        s.autopilot = bool(payload.autopilot)
    storage.save_settings(s, user_id=user_id)
    masked = _mask_profiles(s.profiles)
    return {"ok": True, "settings": {**s.model_dump(), "profiles": masked}}


@app.post("/api/settings/test")
async def test_provider(payload: dict):
    if security.rate_limit_hit(f"ptest:{_uid()}", count=15):
        raise HTTPException(429, "Too many provider tests — try again in a minute.")
    from .models import ProviderProfile

    try:
        profile = ProviderProfile(**payload)
        provider = Provider(profile)
        if not provider.has_key:
            return {"ok": False, "message": "No API key provided"}
        out = provider.complete("You are a connectivity probe. Reply with the single word: OK", "ping", max_tokens=16, temperature=0)
        return {"ok": True, "message": f"Connected · model replied: {out.strip()[:60]}"}
    except (ProviderError, ValueError, NoProviderError) as e:
        return {"ok": False, "message": str(e)}


@app.post("/api/settings/models")
async def list_provider_models(payload: dict):
    from .models import ProviderProfile

    try:
        profile = ProviderProfile(**payload)
    except Exception as e:
        return {"ok": False, "message": f"Invalid profile: {e}"}
    key = (profile.api_key or "").strip()
    if not key or key == API_KEY_MASK or key.startswith("•"):
        try:
            stored = storage.get_profile(profile.id)
            key = (stored.get("api_key") or "").strip()
        except Exception:
            key = ""
        if key and key != API_KEY_MASK and not key.startswith("•"):
            profile.api_key = key
    provider = Provider(profile)
    if not provider.has_key:
        return {"ok": False, "message": "No API key configured — paste a key first"}
    try:
        models = provider.list_models()
        return {"ok": True, "models": models}
    except ProviderError as e:
        return {"ok": False, "message": str(e)}
    except Exception as e:
        return {"ok": False, "message": f"Failed to list models: {e}"}

# ---------- projects ----------
@app.get("/api/projects")
async def list_projects():
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    return {"projects": storage.list_projects(user_id=user_id)}


@app.post("/api/projects")
async def create_project(payload: CreateProjectPayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    name = payload.name or "Untitled Project"
    idea = payload.businessIdea or {}
    proj = storage.create_project(name, idea, user_id=user_id)
    proj = storage.get_project(proj.slug, user_id=user_id)
    return {"project": proj.model_dump()}


@app.get("/api/projects/{slug}")
async def get_project(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    d = proj.model_dump()
    d["tree"] = workspace.build_tree(Path(proj.workspacePath))
    return {"project": d}


@app.post("/api/projects/{slug}/idea")
async def update_idea(slug: str, payload: UpdateIdeaPayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    proj.businessIdea = payload
    proj.status = "idea"
    proj.blueprint = None
    proj.pipeline = {}
    storage.save_project(proj, user_id=user_id)
    return {"project": storage.get_project(slug, user_id=user_id).model_dump()}


@app.delete("/api/projects/{slug}")
async def delete_project(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    if not storage.get_project(slug, user_id=user_id):
        raise HTTPException(404, "Project not found")
    storage.delete_project(slug, user_id=user_id)
    return {"ok": True}


@app.get("/api/projects/{slug}/export")
async def export_project(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    payload = proj.model_dump()
    payload["workspaceFiles"] = workspace.export_workspace(Path(proj.workspacePath))
    return {"ok": True, "project": payload}


@app.post("/api/projects/import")
async def import_project(payload: dict):
    """Recreate a project from a previously exported JSON payload, including generated files."""
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    data = payload.get("project") or payload
    name = data.get("name") or "Untitled Project"
    proj = storage.create_project(name, data.get("businessIdea"), user_id=user_id)
    if data.get("blueprint"):
        from .models import Blueprint

        proj.blueprint = Blueprint(**data["blueprint"])
        proj.status = "architected"
    if data.get("pipeline"):
        proj.pipeline = data["pipeline"]
    if data.get("status"):
        proj.status = data["status"]
    storage.save_project(proj, user_id=user_id)
    if data.get("workspaceFiles"):
        workspace.import_workspace(Path(proj.workspacePath), data["workspaceFiles"])
    return {"ok": True, "project": storage.get_project(proj.slug, user_id=user_id).model_dump()}


@app.post("/api/projects/{slug}/architect")
async def run_architect(slug: str, payload: ArchitectPayload | None = None):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    if security.rate_limit_hit(f"architect:{user_id or 'anon'}", count=10):
        raise HTTPException(429, "Too many architect runs — try again in a minute.")
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    if payload and payload.background:
        # Real-time mode: run the Architect in the background and stream tokens /
        # progress over /ws/pipeline/{slug}. The UI watches for stage completion.
        if orchestrator.is_running(slug, user_id):
            raise HTTPException(409, "A pipeline or architect run is already active for this project.")
        asyncio.create_task(_architect_task(slug, user_id))
        return {"ok": True, "running": True}
    from .engines import architect

    bp = await architect.generate_blueprint(proj)
    proj.blueprint = bp
    proj.status = "architected"
    storage.save_project(proj, user_id=user_id)
    return {"ok": True, "blueprint": bp.model_dump()}


async def _architect_task(slug: str, user_id: str | None):
    """Background architect run: streams live progress and persists the blueprint."""
    from .engines import architect

    orchestrator._RUNNING.add((slug, user_id))
    try:
        proj = storage.get_project(slug, user_id=user_id)
        if not proj:
            return
        storage.update_pipeline(slug, "architect", "running", {"message": "Architect Engine started"}, user_id=user_id)

        def activity(stage, kind, message="", detail=None):
            orchestrator.publish_activity(slug, user_id, stage, kind, message, detail)

        activity("architect", "step", "Designing the complete architectural blueprint…")
        bp = await architect.generate_blueprint(proj, activity=activity)
        proj.blueprint = bp
        proj.status = "architected"
        storage.save_project(proj, user_id=user_id)
        storage.update_pipeline(slug, "architect", "passed",
                                {"message": f"Blueprint ready · completeness {bp.completeness}%"}, user_id=user_id)
        activity("architect", "file", f"Blueprint ready ({len(bp.coreModules)} modules, {len(bp.milestones)} milestones)")
        orchestrator.publish(slug, user_id, PipelineEvent(
            type="progress", stage="architect", status="passed",
            message=f"Blueprint ready · completeness {bp.completeness}%", detail=bp.completeness))
    except Exception as e:
        storage.update_pipeline(slug, "architect", "failed", {"message": f"Architect failed: {e}"}, user_id=user_id)
        orchestrator.publish_activity(slug, user_id, "architect", "step", f"Architect failed: {e}")
        orchestrator.publish(slug, user_id, PipelineEvent(
            type="progress", stage="architect", status="failed", message=f"Architect failed: {e}"))
    finally:
        orchestrator._RUNNING.discard((slug, user_id))


@app.get("/api/projects/{slug}/blueprint")
async def get_blueprint(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    if not proj.blueprint:
        return {"ok": False, "blueprint": None, "message": "No blueprint yet — run the Architect Engine."}
    return {"ok": True, "blueprint": proj.blueprint.model_dump()}


@app.put("/api/projects/{slug}/blueprint")
async def update_blueprint(slug: str, payload: dict):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    from .models import Blueprint

    try:
        bp = Blueprint(**payload)
    except Exception as e:
        raise HTTPException(400, f"Invalid blueprint: {e}") from e
    from .engines import architect

    architect._mark_blueprint(bp)
    proj.blueprint = bp
    proj.status = "architected"
    storage.save_project(proj, user_id=user_id)
    return {"ok": True, "blueprint": bp.model_dump()}


@app.post("/api/projects/{slug}/build")
async def start_build(slug: str, payload: BuildPayload | None = None):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    if security.rate_limit_hit(f"build:{user_id or 'anon'}", count=6):
        raise HTTPException(429, "Too many build starts — wait a minute before retrying.")
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    if not proj.blueprint:
        raise HTTPException(400, "Run the Architect Engine first — a blueprint is required before building.")
    if orchestrator.is_running(slug, user_id):
        raise HTTPException(409, "Pipeline already running for this project — wait for it to finish.")
    profile_id = payload.profile_id if payload else None
    ask_timeout = max(5.0, float(payload.ask_timeout)) if (payload and payload.ask_timeout) else 90.0
    # Persisted Autopilot preference: run the whole pipeline without approval gates.
    try:
        autopilot = bool(storage.load_settings(user_id=user_id).autopilot)
    except Exception:
        autopilot = False
    asyncio.create_task(orchestrator.run_pipeline(
        slug, profile_id, user_id, ask_timeout=ask_timeout, autopilot=autopilot))
    return {"ok": True, "message": "Production pipeline started"}


@app.get("/api/projects/{slug}/plan")
async def get_plan(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    return {"pipeline": proj.pipeline, "status": proj.status}


# ---------- workspace files ----------
@app.get("/api/projects/{slug}/tree")
async def get_tree(slug: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    return {"tree": workspace.build_tree(Path(proj.workspacePath))}


@app.get("/api/projects/{slug}/file")
async def read_file(slug: str, path: str):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    try:
        return {"ok": True, "path": path, "content": workspace.read_file(Path(proj.workspacePath), path)}
    except FileNotFoundError as e:
        raise HTTPException(404, "File not found") from e


@app.put("/api/projects/{slug}/file")
async def write_file(slug: str, payload: FileWritePayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    try:
        p = workspace.write_file(Path(proj.workspacePath), payload.path, payload.content)
        return {"ok": True, "path": str(p.relative_to(Path(proj.workspacePath)))}
    except (PermissionError, KeyError) as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/projects/{slug}/entry")
async def create_entry(slug: str, payload: EntryPayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    workspace.create_entry(Path(proj.workspacePath), payload.path, payload.type)
    return {"ok": True}


@app.post("/api/projects/{slug}/delete")
async def delete_entry(slug: str, payload: EntryPayload):
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    workspace.delete_entry(Path(proj.workspacePath), payload.path)
    return {"ok": True}


@app.post("/api/projects/{slug}/run")
async def run_command(slug: str, payload: RunCommandPayload):
    """Run a command in the project workspace synchronously (returns when finished)."""
    user = auth.get_active_user()
    user_id = user["id"] if user else None
    if security.rate_limit_hit(f"run:{user_id or 'anon'}:{slug}", count=20):
        raise HTTPException(429, "Too many command runs — slow down.")
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        raise HTTPException(404, "Project not found")
    result = await workspace.run_command(Path(proj.workspacePath), payload.command)
    return result.model_dump()


# ---------- websockets ----------
@app.websocket("/ws/pipeline/{slug}")
async def ws_pipeline(websocket: WebSocket, slug: str):
    await websocket.accept()
    auth.resolve_user_from_request(websocket)
    user_id = (auth.get_active_user() or {}).get("id")
    q = await orchestrator.subscribe(slug, user_id=user_id)
    # broadcast current state immediately
    proj = storage.get_project(slug, user_id=user_id)
    if proj:
        await websocket.send_text(PipelineEvent(type="snapshot", stage="state", status=proj.status, detail=proj.pipeline).model_dump_json())
    # Replay persisted activity so the agent's prior steps survive a reload/reconnect.
    if not orchestrator.is_running(slug, user_id):
        for ev in storage.get_activity(slug, user_id):
            await websocket.send_text(ActivityEvent(stage=ev.get("stage", ""), kind=ev.get("kind", ""), message=ev.get("message", ""), detail=ev.get("detail")).model_dump_json())

    async def reader():
        """Inbound lane: user chat / steering / answers to agent questions /
        approval decisions for proposed changes."""
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except (ValueError, TypeError):
                continue
            mtype = str(msg.get("type") or "user_message")
            if mtype == "approval":
                orchestrator.push_decision(slug, user_id, {
                    "approved": bool(msg.get("approved")),
                    "rejected": msg.get("rejected") or [],
                    "text": msg.get("text") or "",
                    "auto_approve_rest": bool(msg.get("auto_approve_rest")),
                    "edits": msg.get("edits") or {},
                })
                continue
            text = str(msg.get("text") or "").strip()
            if text:
                orchestrator.push_user_message(slug, user_id, text)

    reader_task = asyncio.create_task(reader())
    try:
        while True:
            try:
                payload = await asyncio.wait_for(q.get(), timeout=15)
                await websocket.send_text(payload)
            except asyncio.TimeoutError:
                await websocket.send_text(PipelineEvent(type="ping", stage="", status="", message="").model_dump_json())
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        reader_task.cancel()
        await orchestrator.unsubscribe(slug, user_id, q)


@app.websocket("/ws/terminal/{slug}")
async def ws_terminal(websocket: WebSocket, slug: str):
    await websocket.accept()
    auth.resolve_user_from_request(websocket)
    user_id = (auth.get_active_user() or {}).get("id")
    proj = storage.get_project(slug, user_id=user_id)
    if not proj:
        await websocket.close(code=1008)
        return
    cwd = str(Path(proj.workspacePath))

    proc = subprocess.Popen(
        ["powershell", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "-"],
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
    )
    term_id = id(proc)
    _active_terms[term_id] = proc

    async def read_loop():
        loop = asyncio.get_event_loop()
        while proc.poll() is None:
            chunk = await loop.run_in_executor(None, proc.stdout.read, 1024)
            if not chunk:
                break
            await websocket.send_text(chunk.decode("utf-8", errors="replace"))

    writer_task = asyncio.create_task(read_loop())
    try:
        while True:
            data = await websocket.receive_text()
            if data == "\b" or data == "\x7f":
                proc.stdin.write(b"\b \b")
            proc.stdin.write(data.encode("utf-8", errors="replace"))
            proc.stdin.flush()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        writer_task.cancel()
        try:
            proc.stdin.close()
            proc.terminate()
        except Exception:
            pass
        _active_terms.pop(term_id, None)


# ---------- static frontend ----------
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="app")


@app.get("/{path:path}")
async def spa_fallback(path: str):
    if FRONTEND_DIST.exists() and (FRONTEND_DIST / path).exists():
        return FileResponse(FRONTEND_DIST / path)
    if FRONTEND_DIST.exists():
        return FileResponse(FRONTEND_DIST / "index.html")
    return JSONResponse({"ok": False, "message": "Frontend not built. Run `npm run build` in frontend/."})
