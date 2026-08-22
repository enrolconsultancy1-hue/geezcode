from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from .. import providers, workspace
from ..models import Project
from . import prompts

PLACEHOLDER_PATTERNS = [
    r"\bTODO\b",
    r"\bFIXME\b",
    r"\bXXX\b",
    r"\bHACK\b",
    r"\bTBD\b",
    r"\bNOT_IMPLEMENTED\b",
    r"\bnot\s+implemented\b",
    r"\bplaceholder\b",
]


def quick_checks(project: Project) -> list[dict]:
    """Deterministic static checks: syntax validation per language + placeholder scan."""
    issues = []
    base = Path(project.workspacePath)
    if not base.exists():
        return issues
    for rel in workspace.list_files(base):
        p = workspace.safe_resolve(base, rel)
        if not p or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except Exception:
            continue
        if rel.endswith(".py"):
            try:
                ast.parse(text)
            except SyntaxError as e:
                issues.append({"severity": "critical", "file": rel, "location": f"line {e.lineno}", "issue": f"Python syntax error: {e.msg}", "fix": "Fix the syntax error."})
        if rel.endswith((".ts", ".tsx", ".js", ".jsx")):
            # Brace balance heuristic for JS/TS
            if text.count("{") != text.count("}"):
                issues.append({"severity": "critical", "file": rel, "location": "file", "issue": "Unbalanced braces detected", "fix": "Balance braces."})
        if rel.endswith(".json"):
            try:
                json.loads(text)
            except Exception as e:
                issues.append({"severity": "critical", "file": rel, "location": "file", "issue": f"Invalid JSON: {e}", "fix": "Fix JSON syntax."})
        for pat in PLACEHOLDER_PATTERNS:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                issues.append({"severity": "minor", "file": rel, "location": "file", "issue": f"Placeholder/todo marker ('{m.group(0)}')", "fix": "Implement or remove."})
                break
    return issues


async def review_project(project: Project, emit=None, activity=None) -> dict:
    """Review Engine: static checks + (when AI available) an expert code review."""
    base = Path(project.workspacePath)
    issues = quick_checks(project)
    summary = ""

    try:
        provider = providers.Provider.from_profile_id(project.provider)
        model = getattr(provider.profile, "builder_model", None) or provider.profile.model
    except providers.NoProviderError:
        provider = None

    if provider is not None and project.blueprint:
        files = workspace.list_files(base)[:30]
        file_contents = []
        for rel in files:
            try:
                content = workspace.read_file(base, rel)
            except Exception:
                continue
            if len(content) < 50000:
                file_contents.append(f"### {rel}\n```\n{content}\n```")
        from .builder import _blueprint_excerpt

        user = prompts.REVIEW_USER.format(
            blueprint=_blueprint_excerpt(project.blueprint),
            milestone="All milestones (production-readiness review)",
            files="\n".join(files) or "(no files)",
            file_contents="\n\n".join(file_contents[:8]) or "(no readable files)",
        )
        try:
            stream_id = "token-review"
            if activity:
                activity("review", "ai", f"Calling {model} for expert code review…", {"model": model, "stream": stream_id})
            buf = []
            def on_token(chunk):
                buf.append(chunk)
                if activity and sum(len(c) for c in buf) >= 200:
                    activity("review", "token", "".join(buf), {"model": model, "stream": stream_id})
                    buf.clear()
            try:
                summary = await provider.stream(
                    prompts.REVIEW_SYSTEM, user, model=model,
                    max_tokens=min(int(provider.profile.max_tokens) + 4096, 32000),
                    on_token=on_token,
                )
            except providers.ProviderError:
                summary = provider.complete(
                    prompts.REVIEW_SYSTEM, user, model=model,
                    max_tokens=min(int(provider.profile.max_tokens) + 4096, 32000))
            if buf:
                activity("review", "token", "".join(buf), {"model": model, "stream": stream_id})
                buf.clear()
            ai_issues = _parse_review_issues(summary)
            issues.extend(ai_issues)
        except providers.ProviderError as e:
            summary = f"(AI review skipped: {e})"

    critical = [i for i in issues if i.get("severity") == "critical"]
    major = [i for i in issues if i.get("severity") == "major"]
    return {
        "issues": issues,
        "critical": critical,
        "major": major,
        "pass": len(critical) <= 1,  # hard blockers fail the gate
        "message": f"{len(issues)} findings ({len(critical)} critical, {len(major)} major)",
        "summary": summary,
    }


def _parse_review_issues(text: str) -> list[dict]:
    issues = []
    data = providers.extract_json(text)
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                issues.append({
                    "severity": str(item.get("severity", "major")).lower(),
                    "file": str(item.get("file", "?")),
                    "location": str(item.get("location", "file")),
                    "issue": str(item.get("issue", "")),
                    "fix": str(item.get("fix", "")),
                })
    elif isinstance(data, dict) and isinstance(data.get("issues"), list):
        for item in data["issues"]:
            issues.append({
                "severity": str(item.get("severity", "major")).lower(),
                "file": str(item.get("file", "?")),
                "location": str(item.get("location", "file")),
                "issue": str(item.get("issue", "")),
                "fix": str(item.get("fix", "")),
            })
    if not issues:
        issues.append({"severity": "minor", "file": "-", "location": "review", "issue": "No actionable findings parsed; review summary below.", "fix": "None", "review": text[:2000]})
    return issues
