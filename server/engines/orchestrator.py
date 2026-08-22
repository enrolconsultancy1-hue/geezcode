from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict, deque

from .. import storage
from ..models import ActivityEvent, PipelineEvent
from . import architect, builder, deploy, docs, quality, review

# In-process pub/sub so websocket clients can watch pipeline progress.
# All access happens on the single asyncio loop thread, so plain dicts suffice.
_SUBSCRIBERS: dict[tuple[str, str | None], set[asyncio.Queue]] = defaultdict(set)

# In-flight guard so the same project (per user) can't be built twice concurrently.
_RUNNING: set[tuple[str, str | None]] = set()

# User → agent messages (steering notes / answers / approval decisions), keyed
# per project+user. Items are dicts: {"type": "text"|"decision", ...}. Bounded so
# a chatty client can't grow memory unbounded.
_INBOXES: dict[tuple[str, str | None], deque] = defaultdict(lambda: deque(maxlen=50))

ASK_POLL_INTERVAL = 0.3
DEFAULT_ASK_TIMEOUT = 90.0


def is_running(slug: str, user_id: str | None = None) -> bool:
    return (slug, user_id) in _RUNNING


def publish(slug: str, user_id: str | None, event: PipelineEvent) -> None:
    payload = event.model_dump_json()
    for q in list(_SUBSCRIBERS.get((slug, user_id), set())):
        try:
            q.put_nowait(payload)
        except Exception:
            pass


def publish_activity(slug: str, user_id: str | None, stage: str, kind: str, message: str = "", detail=None) -> None:
    event = ActivityEvent(stage=stage, kind=kind, message=message, detail=detail)
    publish(slug, user_id, event)
    try:
        storage.append_activity(slug, user_id, stage, kind, message, detail)
    except Exception:
        pass


# ────────────────────────────────────────────────────────────────
# Real-time user ↔ agent interaction channel (Antigravity-style)
# ────────────────────────────────────────────────────────────────

def push_user_message(slug: str, user_id: str | None, text: str) -> None:
    """Queue a message from the UI for the running agent. Echoed to all clients
    as a 'user' activity so every viewer sees who said what."""
    text = (text or "").strip()
    if not text:
        return
    _INBOXES[(slug, user_id)].append({"type": "text", "text": text})
    publish_activity(slug, user_id, "agent", "user", text)


def push_decision(slug: str, user_id: str | None, decision: dict) -> None:
    """Queue an approval decision from the UI for a pending proposal."""
    entry = {
        "type": "decision",
        "approved": bool(decision.get("approved")),
        "rejected": [str(p) for p in (decision.get("rejected") or [])],
        "text": str(decision.get("text") or "").strip(),
        "auto_approve_rest": bool(decision.get("auto_approve_rest")),
        # path -> edited content the user tweaked before approving
        "edits": {str(k): str(v) for k, v in (decision.get("edits") or {}).items()},
    }
    _INBOXES[(slug, user_id)].append(entry)
    verdict = "approved" if entry["approved"] else "rejected"
    extra = f" · excluded {len(entry['rejected'])} file(s)" if entry["rejected"] else ""
    if entry["edits"]:
        extra += f" · hand-edited {len(entry['edits'])} file(s)"
    if entry["auto_approve_rest"]:
        extra += " · no more approval gates this build"
    publish_activity(slug, user_id, "agent", "approval_ack",
                     f"You {verdict} the proposal{extra}.", {"decision": {k: v for k, v in entry.items() if k != "edits"}})


def _pop_of_type(key: tuple[str, str | None], wanted: str):
    """Pop the oldest inbox item of `wanted` type, leaving other types queued
    (a pending approval decision must not be eaten by an ask waiter, and vice versa)."""
    inbox = _INBOXES.get(key)
    if not inbox:
        return None
    for i, item in enumerate(inbox):
        if item.get("type") == wanted:
            remaining = deque((x for j, x in enumerate(inbox) if j != i), maxlen=inbox.maxlen)
            _INBOXES[key] = remaining
            return item
    return None


def take_user_messages(slug: str, user_id: str | None) -> list[str]:
    """Drain queued steering notes (used between milestones / fix rounds)."""
    out = []
    while True:
        item = _pop_of_type((slug, user_id), "text")
        if item is None:
            break
        out.append(item["text"])
    return out


def has_subscribers(slug: str, user_id: str | None) -> bool:
    """True when at least one UI client is watching this pipeline live."""
    return bool(_SUBSCRIBERS.get((slug, user_id)))


async def ask_user(
    slug: str,
    user_id: str | None,
    question: str,
    *,
    timeout: float = DEFAULT_ASK_TIMEOUT,
    detail=None,
) -> str | None:
    """Ask the user a question mid-pipeline and wait for their reply.

    Streams the question to every connected client as an 'ask' activity.
    Returns the reply text, or None when nobody answers within `timeout`
    or nobody is connected — engines then proceed autonomously.
    """
    if not has_subscribers(slug, user_id):
        return None
    payload = {"question": question, "timeout": timeout}
    if detail:
        payload.update(detail)
    publish_activity(slug, user_id, "agent", "ask", question, payload)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(timeout, 1.0)
    while loop.time() < deadline:
        item = _pop_of_type((slug, user_id), "text")
        if item:
            reply = item["text"]
            publish_activity(slug, user_id, "agent", "reply_ack", "User guidance received — applying it now.", {"reply": reply})
            return reply
        await asyncio.sleep(ASK_POLL_INTERVAL)
    publish_activity(slug, user_id, "agent", "step", "No reply in time — proceeding autonomously.")
    return None


async def request_approval(
    slug: str,
    user_id: str | None,
    summary: str,
    files: list[dict],
    *,
    timeout: float = DEFAULT_ASK_TIMEOUT,
) -> dict | None:
    """Antigravity-style pause-for-approval gate.

    Streams a proposal (files + diffs) to every connected client and waits for a
    decision. Returns:
      None                          -> nobody watching; auto-approve
      {"approved": True,  "rejected": [paths]}  -> write all but `rejected`
      {"approved": False, ...}       -> skip the proposed writes entirely
    On timeout it auto-approves (with a note) so an idle UI never wedges a build.
    """
    if not has_subscribers(slug, user_id):
        return None
    req_id = uuid.uuid4().hex[:10]
    capped = []
    for f in files[:24]:
        c = dict(f)
        if isinstance(c.get("diff"), str) and len(c["diff"]) > 6000:
            c["diff"] = c["diff"][:6000] + "\n… (truncated)"
        capped.append(c)
    publish_activity(
        slug, user_id, "agent", "approval_request",
        summary or f"Approve {len(files)} file change(s)?",
        {"id": req_id, "files": capped, "total_files": len(files), "timeout": timeout},
    )
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(timeout, 1.0)
    while loop.time() < deadline:
        item = _pop_of_type((slug, user_id), "decision")
        if item:
            decision = {
                "approved": bool(item.get("approved")),
                "rejected": list(item.get("rejected") or []),
                "text": str(item.get("text") or ""),
                "auto_approve_rest": bool(item.get("auto_approve_rest")),
                "edits": dict(item.get("edits") or {}),
            }
            publish_activity(slug, user_id, "agent", "step",
                             f"Proposal {req_id} {'approved' if decision['approved'] else 'skipped'}.")
            return decision
        await asyncio.sleep(ASK_POLL_INTERVAL)
    publish_activity(slug, user_id, "agent", "step",
                     f"No approval in time for proposal {req_id} — auto-approved.")
    return {"approved": True, "rejected": [], "text": "", "timed_out": True}


class Interaction:
    """Per-run handle handed to engines so they can converse with the user."""

    def __init__(self, slug: str, user_id: str | None, timeout: float = DEFAULT_ASK_TIMEOUT):
        self.slug = slug
        self.user_id = user_id
        self.timeout = timeout
        self.auto_approve = False  # set by "approve rest" or persisted Autopilot

    async def ask(self, question: str) -> str | None:
        if self.auto_approve:
            return None  # autopilot: no checkpoint questions, chat steering still works
        return await ask_user(self.slug, self.user_id, question, timeout=self.timeout)

    async def request_approval(self, summary: str, files: list[dict]) -> dict | None:
        if self.auto_approve:
            return None  # user opted out of further gates for this build → auto-approve
        decision = await request_approval(self.slug, self.user_id, summary, files, timeout=self.timeout)
        if decision and decision.get("auto_approve_rest"):
            self.auto_approve = True
        return decision

    def drain_notes(self) -> list[str]:
        return take_user_messages(self.slug, self.user_id)


async def subscribe(slug: str, user_id: str | None = None) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=2000)
    _SUBSCRIBERS[(slug, user_id)].add(q)
    return q


async def unsubscribe(slug: str, user_id: str | None, q: asyncio.Queue) -> None:
    _SUBSCRIBERS.get((slug, user_id), set()).discard(q)


async def run_pipeline(slug: str, profile_id: str | None = None, user_id: str | None = None, *, ask_timeout: float = DEFAULT_ASK_TIMEOUT, autopilot: bool = False) -> dict:
    """Orchestrator Engine: chains Architect → Builder → Review → Fix-loop → Quality → Docs
    → Package until the production-readiness gate is satisfied."""
    if (slug, user_id) in _RUNNING:
        raise RuntimeError(f"Pipeline already running for {slug}")
    _RUNNING.add((slug, user_id))
    _INBOXES.pop((slug, user_id), None)
    try:
        storage.clear_activity(slug, user_id)
        inter = Interaction(slug, user_id, timeout=max(5.0, float(ask_timeout)))
        if autopilot:
            inter.auto_approve = True
            publish_activity(slug, user_id, "agent", "step",
                             "Autopilot is ON — building without approval gates. You can still steer via chat.")
        return await _run(slug, profile_id, user_id, inter)
    finally:
        _RUNNING.discard((slug, user_id))
        _INBOXES.pop((slug, user_id), None)


async def _run(slug: str, profile_id: str | None, user_id: str | None, interact: Interaction) -> dict:
    project = storage.get_project(slug, user_id)
    if not project:
        raise ValueError(f"Unknown project {slug}")
    if profile_id:
        project.provider = profile_id
        storage.save_project(project, user_id)
    storage.update_pipeline(slug, "architect", "running", {"message": "Architect Engine started"}, user_id=user_id)

    def emit(stage, status, message, detail=None):
        event = PipelineEvent(type="progress", stage=stage, status=status, message=message, detail=detail)
        publish(slug, user_id, event)
        storage.update_pipeline(slug, stage, status, {"message": message, "detail": detail}, user_id=user_id)

    def activity(stage, kind, message="", detail=None):
        publish_activity(slug, user_id, stage, kind, message, detail)

    results = {"architect": None, "builder": None, "review": None, "quality": None, "docs": None, "package": None, "deploy": None}

    # 1. ARCHITECT — blueprint
    activity("architect", "step", "Designing the complete architectural blueprint…")
    emit("architect", "running", "Designing the complete architectural blueprint…")
    try:
        bp = await architect.generate_blueprint(project, activity=activity)
        project.blueprint = bp
        project.status = "architected"
        project = storage.save_project(project, user_id)
        results["architect"] = {"completeness": bp.completeness, "modules": len(bp.coreModules), "milestones": len(bp.milestones), "generatedBy": bp.generatedBy}
        activity("architect", "file", f"Blueprint ready ({len(bp.coreModules)} modules, {len(bp.milestones)} milestones)")
        emit("architect", "passed", f"Blueprint ready · completeness {bp.completeness}% · {len(bp.coreModules)} modules · {len(bp.milestones)} milestones", bp.completeness)
    except Exception as e:
        activity("architect", "step", f"Architect failed: {e}")
        emit("architect", "failed", f"Architect failed: {e}")
        raise

    # 2. BUILDER — write the code
    activity("builder", "step", "Builder Engine writing real code…")
    emit("builder", "running", "Builder Engine writing real code…")
    try:
        def on_progress(done, total, file):
            emit("builder", "running", f"building {done}/{total} milestones · {file}")
        results["builder"] = await builder.build_project(project, emit=emit, on_progress=on_progress, activity=activity, interact=interact)
        project = storage.get_project(slug, user_id)
        activity("builder", "file", f"Builder wrote {results['builder']['count']} files ({results['builder']['mode']})")
        emit("builder", "passed", f"Builder wrote {results['builder']['count']} files ({results['builder']['mode']})")
    except Exception as e:
        activity("builder", "step", f"Builder failed: {e}")
        emit("builder", "failed", f"Builder failed: {e}")
        raise

    # 3. REVIEW — production-readiness review (with fix loop)
    fix_rounds = 0
    max_fix_rounds = 3
    while fix_rounds < max_fix_rounds:
        activity("review", "step", f"Review Engine inspecting build (round {fix_rounds + 1})…")
        emit("review", "running", f"Review Engine inspecting build (round {fix_rounds + 1})…")
        rep = await review.review_project(project, emit=emit, activity=activity)
        results["review"] = {"pass": rep["pass"], "message": rep["message"], "issues": rep["issues"][:20]}
        if rep["pass"] or fix_rounds >= max_fix_rounds - 1:
            activity("review", "file", f"{rep['message']}")
            emit("review", "passed", rep["message"], rep)
            break
        activity("review", "step", f"Critical findings found — Builder applying fixes (round {fix_rounds + 1})…")
        emit("review", "running", f"Critical findings found — Builder applying fixes (round {fix_rounds + 1})…")
        user_notes = interact.drain_notes()
        fix_brief = rep["summary"] or json.dumps(rep["issues"])
        if user_notes:
            fix_brief = "User steering notes:\n- " + "\n- ".join(user_notes) + "\n\n" + fix_brief
        fixed = await builder.apply_fixes(project, fix_brief, emit=emit, activity=activity, interact=interact)
        project = storage.get_project(slug, user_id)
        activity("review", "file", f"Applied {fixed} fixed files; re-reviewing…")
        emit("review", "running", f"Applied {fixed} fixed files; re-reviewing…")
        fix_rounds += 1

    # 4. QUALITY — install + lint + test
    activity("quality", "step", "Quality Engine: install, lint, test…")
    emit("quality", "running", "Quality Engine: install, lint, test…")
    try:
        cmds = quality.default_quality_commands(project)
        rep = await quality.run_quality(project, cmds, emit=emit, activity=activity)
        results["quality"] = rep
        activity("quality", "file", rep["message"])
        emit("quality", "passed" if rep["pass"] else "warning", rep["message"], rep)
    except Exception as e:
        activity("quality", "step", f"Quality gate skipped: {e}")
        emit("quality", "warning", f"Quality gate skipped: {e}")
        results["quality"] = {"pass": False, "message": f"skipped: {e}", "results": []}

    # 5. DOCS — production documentation
    activity("docs", "step", "Docs Engine writing production documentation…")
    emit("docs", "running", "Docs Engine writing production documentation…")
    try:
        rep = await docs.generate_docs(project, emit=emit, activity=activity)
        results["docs"] = rep
        activity("docs", "file", f"Documentation ready ({rep['count']} files)")
        emit("docs", "passed", f"Documentation ready ({rep['count']} files)")
    except Exception as e:
        activity("docs", "step", f"Docs skipped: {e}")
        emit("docs", "warning", f"Docs skipped: {e}")
        results["docs"] = {"count": 0, "message": f"skipped: {e}"}

    # 6. PACKAGE — build a deployable artifact
    activity("package", "step", "Package Engine producing the production artifact…")
    emit("package", "running", "Package Engine producing the production artifact…")
    try:
        rep = await quality.run_package(project, emit=emit, activity=activity)
        results["package"] = rep
        activity("package", "file", rep["message"])
        emit("package", "passed" if rep["pass"] else "warning", rep["message"], rep)
    except Exception as e:
        activity("package", "step", f"Packaging skipped: {e}")
        emit("package", "warning", f"Packaging skipped: {e}")
        results["package"] = {"pass": False, "message": f"skipped: {e}"}

    # 7. DEPLOY — produce deployment assets in the workspace
    activity("deploy", "step", "Deploy Engine producing deployment assets…")
    emit("deploy", "running", "Deploy Engine producing deployment assets…")
    try:
        rep = await deploy.generate_deploy(project, emit=emit, activity=activity)
        results["deploy"] = rep
        activity("deploy", "file", rep["message"])
        emit("deploy", "passed", rep["message"], rep)
    except Exception as e:
        activity("deploy", "step", f"Deploy failed: {e}")
        emit("deploy", "failed", f"Deploy failed: {e}")
        results["deploy"] = {"pass": False, "message": f"failed: {e}", "files": []}

    project = storage.get_project(slug, user_id)
    if project is None:
        # Project was deleted mid-pipeline — abort cleanly so the background
        # task never raises a leaked exception.
        return results
    review_ok = bool(results.get("review") and results["review"].get("pass"))
    quality_ok = bool(results.get("quality") and results["quality"].get("pass"))
    package_ok = bool(results.get("package") and results["package"].get("pass"))
    deploy_ok = bool(results.get("deploy") and results["deploy"].get("pass"))
    failed_stages = [
        name for name, ok in [
            ("review", review_ok),
            ("quality", quality_ok),
            ("package", package_ok),
            ("deploy", deploy_ok),
        ] if not ok
    ]
    if failed_stages:
        project.status = "failed"
        project.pipeline["gate"] = {"status": "failed", "updatedAt": storage.now(), "detail": results}
        storage.save_project(project, user_id)
        activity("gate", "step", f"Production gate blocked — resolve these stages: {', '.join(failed_stages)}.")
        emit("gate", "failed", f"Production gate blocked — resolve these stages: {', '.join(failed_stages)}.", results)
        return results

    project.status = "ready"
    project.pipeline["gate"] = {"status": "passed", "updatedAt": storage.now(), "detail": results}
    storage.save_project(project, user_id)
    activity("gate", "step", "🚀 Production gate passed — project is ready to ship.")
    emit("gate", "passed", "🚀 Production gate passed — project is ready to ship.", results)
    return results
