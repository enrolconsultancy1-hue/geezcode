from __future__ import annotations

import difflib
import json
import subprocess
from pathlib import Path

from .. import providers, workspace
from ..models import Project
from . import prompts
from .scaffold import scaffold_files

MAX_FILES_PER_CALL = 40
MAX_REPO_CONTEXT_FILES = 60
PREVIEW_LINES = 25
PROPOSAL_CONTENT_CAP = 32_000  # max chars of old/new content shipped in a proposal card


def _steering_block(notes: list[str]) -> str:
    """Format user steering notes as a prompt section (empty when none)."""
    clean = [n.strip() for n in notes if n and n.strip()]
    if not clean:
        return ""
    return ("\nThe user is watching you build in real time and sent these instructions — "
            "honor them precisely:\n" + "\n".join(f"- {n}" for n in clean) + "\n")


def _cap_content(text: str) -> str:
    text = text or ""
    if len(text) > PROPOSAL_CONTENT_CAP:
        return text[:PROPOSAL_CONTENT_CAP] + "\n… (truncated)"
    return text


def _apply_user_edits(files: list[dict], edits: dict) -> int:
    """Overlay the user's hand-edits from an approval card onto the proposal.
    Mutates `files` in place; returns how many files were edited."""
    if not edits:
        return 0
    n = 0
    for f in files:
        if f["path"] in edits:
            f["content"] = edits[f["path"]]
            n += 1
    return n


def _proposal_files(ws: Path, files: list[dict]) -> list[dict]:
    """Build the review payload shown in an approval card: per-file mode, diff stats,
    and (capped) before/after contents so the UI can render a real diff viewer."""
    proposal = []
    for f in files:
        old = ""
        resolved = workspace.safe_resolve(ws, f["path"])
        if resolved and resolved.exists():
            try:
                old = workspace.read_file(ws, f["path"])
            except Exception:
                old = ""
        diff = make_diff(old, f["content"]) or "\n".join(f"+ {seg}" for seg in f["content"].splitlines())
        added = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
        proposal.append({
            "path": f["path"],
            "mode": "edit" if old else "create",
            "added": added,
            "removed": removed,
            "diff": _cap_content(diff),
            "old": _cap_content(old),
            "new": _cap_content(f["content"]),
        })
    return proposal


def make_diff(old: str, new: str) -> str:
    """Unified diff between two file contents (empty old = new file)."""
    old_lines = (old or "").splitlines(keepends=True)
    new_lines = (new or "").splitlines(keepends=True)
    diff = "".join(difflib.unified_diff(old_lines, new_lines, fromfile="a", tofile="b", n=3))
    return diff


def emit_file(activity, stage, rel, old_content, new_content):
    """Publish a per-file write/edit activity event with a real diff."""
    if not activity:
        return
    diff = make_diff(old_content, new_content)
    if not diff:
        diff = "\n".join(f"+ {seg}" for seg in new_content.splitlines())
    added = sum(1 for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    activity(stage, "file", f"{rel}", {
        "path": rel,
        "mode": "edit" if old_content else "create",
        "old": old_content,
        "diff": diff,
        "added": added,
        "removed": removed,
    })


def git_commit(ws: Path) -> str:
    """Best-effort: turn the generated workspace into a git repo with a clean first commit."""
    try:
        subprocess.run(["git", "init", "-q"], cwd=ws, check=True, capture_output=True, timeout=60)
        subprocess.run(["git", "add", "-A"], cwd=ws, check=True, capture_output=True, timeout=60)
        subprocess.run(
            ["git", "-c", "user.name=geezcodE", "-c", "user.email=build@geezcode.local",
             "commit", "-q", "-m", "Initial scaffold from the geezcodE pipeline"],
            cwd=ws, check=True, capture_output=True, timeout=120,
        )
        return "repo+initial-commit"
    except Exception as e:
        return f"git skipped ({type(e).__name__})"


async def build_project(project: Project, emit=None, on_progress=None, activity=None, interact=None) -> dict:
    """Builder Engine: consumes the blueprint and writes real code into the workspace.
    Uses a frontier model as an agent; if none is configured, falls back to a rich
    offline scaffold so the app is still born, runnable, and shippable."""
    def _e(msg):
        if emit:
            emit("builder", "running", msg)

    bp = project.blueprint
    ws = Path(project.workspacePath)
    ws.mkdir(parents=True, exist_ok=True)
    milestones = bp.milestones if bp else []
    build_order = bp.buildOrder if bp else [m.id for m in milestones]

    if milestones:
        ordered = [m for m in milestones if m.id in build_order]
        ordered += [m for m in milestones if m.id not in build_order]
    else:
        ordered = milestones

    try:
        provider = providers.Provider.from_profile_id(project.provider)
    except providers.NoProviderError:
        provider = None

    if provider is None:
        _e("No AI provider configured — using the offline scaffold engine (solid, runnable, production-flavored starter).")
        if activity:
            activity("builder", "step", "No AI provider configured — using the offline scaffold engine.")
        if activity:
            activity("builder", "plan", "Offline scaffold: generating a full-stack, production-flavored starter", {"milestone": None, "tasks": [f"{m.id}: {m.name}" for m in (bp.milestones or [])]})
        files = scaffold_files(project)
        written = []
        for rel, content in files.items():
            old = workspace.read_file(ws, rel) if (workspace.safe_resolve(ws, rel) or Path(ws, rel)).exists() else ""
            workspace.write_file(ws, rel, content)
            written.append(rel)
            emit_file(activity, "builder", rel, old, content)
            if on_progress:
                on_progress(len(written), len(files), rel)
        git = git_commit(ws)
        return {"count": len(written), "files": written, "mode": "offline-scaffold", "git": git}

    result = await _ai_build(project, provider, ordered, ws, _e, on_progress, activity, interact)
    result["git"] = git_commit(ws)
    return result


async def _ai_build(project, provider, ordered, ws, _e, on_progress, activity=None, interact=None) -> dict:
    model = getattr(provider.profile, "builder_model", None) or provider.profile.model
    bp = project.blueprint
    blueprint_text = _blueprint_excerpt(bp)
    total_written = []

    for idx, ms in enumerate(ordered, start=1):
        if activity:
            activity("builder", "plan", ms.objective or f"Build milestone {ms.id}", {"milestone": ms.id, "name": ms.name, "tasks": ms.tasks})
        _e(f"Building {ms.id} {ms.name} — {len(ms.filesToCreate)} planned files")
        if activity:
            activity("builder", "step", f"Building milestone {ms.id} {ms.name} — {len(ms.filesToCreate)} planned files", {"milestone": ms.id})

        # Real-time checkpoint: let the user steer before code gets written.
        steering_notes = []
        if interact is not None:
            steering_notes.extend(interact.drain_notes())
            question = (
                f"Next milestone: {ms.id} — {ms.name}. Objective: {ms.objective or 'n/a'}. "
                f"I plan to create: {', '.join(ms.filesToCreate[:12]) or 'supporting files as needed'}. "
                "Reply with any adjustments, or I'll start writing this milestone now."
            )
            reply = await interact.ask(question)
            if reply:
                _e(f"  steered by user: {reply[:120]}")
                steering_notes.append(reply)
        repo_state = _repo_state(ws)
        user = prompts.BUILDER_USER.format(
            blueprint=blueprint_text,
            repo_state=repo_state,
            milestone=f"{ms.id}: {ms.name} — {ms.objective}\nTasks: " + "\n".join(f"- {t}" for t in ms.tasks) +
                      "\nFiles to create: " + ", ".join(ms.filesToCreate) +
                      "\nDefinition of done: " + "\n".join(f"- {d}" for d in ms.definitionsOfDone),
            steering=_steering_block(steering_notes),
        )
        stream_id = f"token-builder-{idx}"
        if activity:
            activity("builder", "ai", f"Calling {model} for milestone {ms.id}…", {"model": model, "milestone": ms.id, "stream": stream_id})
        buf = []
        def on_token(chunk):
            buf.append(chunk)
            if activity and sum(len(c) for c in buf) >= 200:
                activity("builder", "token", "".join(buf), {"model": model, "milestone": ms.id, "stream": stream_id})
                buf.clear()
        try:
            raw = await provider.stream(
                prompts.BUILDER_SYSTEM, user, model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000),
                on_token=on_token,
            )
        except providers.ProviderError:
            raw = provider.complete(
                prompts.BUILDER_SYSTEM, user, model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000))
        if buf and activity:
            activity("builder", "token", "".join(buf), {"model": model, "milestone": ms.id, "stream": stream_id})
            buf.clear()
        reasoning = _extract_reasoning(raw)
        if reasoning and activity:
            activity("builder", "reasoning", reasoning, {"model": model, "milestone": ms.id})
        files = _extract_file_list(raw)
        n = 0

        # Antigravity-style pause-for-approval: propose the milestone's changes
        # and wait for the user's decision before anything touches disk.
        if files and interact is not None:
            proposal = _proposal_files(ws, files)
            summary = (
                f"Milestone {ms.id} — {ms.name}: {len(files)} file(s) ready "
                f"({sum(1 for p in proposal if p['mode'] == 'create')} new, "
                f"{sum(1 for p in proposal if p['mode'] == 'edit')} edited). Approve to write?"
            )
            decision = await interact.request_approval(summary, proposal)
            if decision is not None:
                rejected = set(decision.get("rejected") or [])
                if rejected:
                    skipped = [f for f in files if f["path"] in rejected]
                    files = [f for f in files if f["path"] not in rejected]
                    if activity:
                        activity("builder", "step",
                                 f"Excluded {len(skipped)} rejected file(s): " + ", ".join(f["path"] for f in skipped[:10]),
                                 {"milestone": ms.id, "rejected": sorted(rejected)})
                    _e(f"  user excluded {len(skipped)} file(s)")
                edited = _apply_user_edits(files, decision.get("edits") or {})
                if edited and activity:
                    activity("builder", "step", f"Applied your hand-edits to {edited} file(s) before writing.",
                             {"milestone": ms.id, "edited": edited})
                if not decision.get("approved"):
                    if activity:
                        activity("builder", "step", f"Skipped milestone {ms.id} — proposal not approved.",
                                 {"milestone": ms.id})
                    _e(f"  ⏭ skipped {ms.id} — not approved")
                    continue

        for f in files:
            old = ""
            resolved = workspace.safe_resolve(ws, f["path"])
            if resolved and resolved.exists():
                try:
                    old = workspace.read_file(ws, f["path"])
                except Exception:
                    old = ""
            workspace.write_file(ws, f["path"], f["content"])
            total_written.append(f["path"])
            n += 1
            emit_file(activity, "builder", f["path"], old, f["content"])
            if on_progress:
                on_progress(idx, len(ordered), f"{ms.id} · {f['path']}")
        if not files:
            _e(f"  ⚠ No files produced for {ms.id} — continuing to next milestone")
            if activity:
                activity("builder", "step", f"No files produced for {ms.id} — continuing to next milestone", {"milestone": ms.id})
            continue
        _e(f"  wrote {n} files")
        if activity:
            activity("builder", "step", f"Wrote {n} files for {ms.id}", {"milestone": ms.id, "count": n})

    return {"count": len(total_written), "files": total_written, "mode": "ai-agent"}


def _extract_file_list(raw: str) -> list[dict]:
    data = providers.extract_json(raw)
    entries = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("path") and "content" in item:
                entries.append({"path": str(item["path"]), "content": str(item["content"])})
    elif isinstance(data, dict):
        # some models return {files:[...]} or {"files": {"path": content}}
        files = data.get("files")
        if isinstance(files, list):
            for item in files:
                if isinstance(item, dict) and item.get("path") and "content" in item:
                    entries.append({"path": str(item["path"]), "content": str(item["content"])})
        elif isinstance(files, dict):
            for p, c in files.items():
                entries.append({"path": str(p), "content": str(c)})
    seen = set()
    out = []
    for e in entries:
        if e["path"] not in seen:
            seen.add(e["path"])
            out.append(e)
    return out[:MAX_FILES_PER_CALL]


def _extract_reasoning(raw: str) -> str:
    # Pull a natural-language reasoning/summary field from a model response.
    try:
        data = providers.extract_json(raw)
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("reasoning") or data.get("plan") or data.get("summary") or "").strip()


def _repo_state(base: Path) -> str:
    files = workspace.list_files(base)[:MAX_REPO_CONTEXT_FILES]
    if not files:
        return "(empty repository — you are creating the foundation)"
    lines = []
    for rel in files:
        try:
            content = workspace.read_file(base, rel)
        except Exception:
            content = ""
        preview = "\n".join(content.splitlines()[:PREVIEW_LINES])[:1600]
        lines.append(f"### {rel}\n```\n{preview}\n```")
    return "\n\n".join(lines)


def _blueprint_excerpt(bp) -> str:
    def _mods():
        out = []
        for m in bp.coreModules or []:
            out.append(
                f"### {m.id} {m.name} — {m.purpose}\n"
                f"Responsibilities: {', '.join(m.responsibilities)}\n"
                f"Files: {', '.join(m.files)}\n"
                f"Acceptance: {', '.join(m.acceptance)}"
            )
        return "\n".join(out)

    return f"""PROJECT: {bp.projectName}
SUMMARY: {bp.summary}
TECH STACK: {json.dumps(bp.techStack, indent=2) if bp.techStack else ''}
ARCHITECTURE:
{bp.systemArchitecture}

DATA FLOW:
{bp.dataFlow}

DIRECTORY STRUCTURE:
{bp.directoryStructure}

DATABASE SCHEMA:
{bp.databaseSchema}

API DESIGN:
{bp.apiDesign}

AUTH:
{bp.authDesign}

SECURITY:
{bp.securityConsiderations}

DEPLOYMENT:
{bp.deploymentArchitecture}

CORE MODULES:
{_mods()}

BUILD ORDER: {', '.join(bp.buildOrder)}"""


async def apply_fixes(project: Project, review_text: str, emit=None, on_progress=None, activity=None, interact=None) -> int:
    """Builder responds to a review and rewrites affected files."""
    ws = Path(project.workspacePath)
    try:
        provider = providers.Provider.from_profile_id(project.provider)
    except providers.NoProviderError:
        return 0
    bp = project.blueprint
    model = getattr(provider.profile, "builder_model", None) or provider.profile.model
    repo_state = _repo_state(ws)
    steering_notes = []
    if interact is not None:
        steering_notes.extend(interact.drain_notes())
    user = prompts.FIX_USER.format(
        milestone="All milestones (post-review fixes)",
        review=review_text[:16000],
        repo_state=repo_state,
        blueprint=_blueprint_excerpt(bp),
        steering=_steering_block(steering_notes),
    )
    stream_id = "token-fix"
    if activity:
        activity("builder", "ai", f"Calling {model} to apply review fixes…", {"model": model, "stream": stream_id})
    buf = []
    def on_token(chunk):
        buf.append(chunk)
        if activity and sum(len(c) for c in buf) >= 200:
            activity("builder", "token", "".join(buf), {"model": model, "stream": stream_id})
            buf.clear()
    try:
        raw = await provider.stream(
            prompts.FIX_SYSTEM, user, model=model,
            max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000),
            on_token=on_token,
        )
    except providers.ProviderError:
        raw = provider.complete(
            prompts.FIX_SYSTEM, user, model=model,
            max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000))
    if buf and activity:
        activity("builder", "token", "".join(buf), {"model": model, "stream": stream_id})
        buf.clear()
    reasoning = _extract_reasoning(raw)
    if reasoning and activity:
        activity("builder", "reasoning", reasoning, {"model": model})
    files = _extract_file_list(raw)

    # Approval gate also guards review-driven fixes.
    if files and interact is not None:
        proposal = _proposal_files(ws, files)
        summary = f"Review fixes ready: {len(files)} file(s) to rewrite. Approve to apply?"
        decision = await interact.request_approval(summary, proposal)
        if decision is not None:
            rejected = set(decision.get("rejected") or [])
            if rejected:
                files = [f for f in files if f["path"] not in rejected]
                if activity:
                    activity("builder", "step", f"Excluded {len(rejected)} rejected fix file(s).")
            _apply_user_edits(files, decision.get("edits") or {})
            if not decision.get("approved"):
                if activity:
                    activity("builder", "step", "Fix proposal not approved — no files changed.")
                if emit:
                    emit("builder", "running", "  fix proposal skipped by user")
                return 0

    for f in files:
        old = ""
        resolved = workspace.safe_resolve(ws, f["path"])
        if resolved and resolved.exists():
            try:
                old = workspace.read_file(ws, f["path"])
            except Exception:
                old = ""
        try:
            workspace.write_file(ws, f["path"], f["content"])
            emit_file(activity, "builder", f["path"], old, f["content"])
        except Exception:
            continue
    if emit:
        emit("builder", "running", f"  applied {len(files)} review-driven fixes")
    if activity:
        activity("builder", "file", f"Applied {len(files)} review-driven fixes")
    return len(files)
