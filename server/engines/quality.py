from __future__ import annotations

import json
from pathlib import Path

from .. import workspace
from ..models import Project


# Detect the project flavor so the quality engine runs the right commands.
def _manifest(root: Path) -> dict:
    data = {}
    for fname in ("package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod"):
        p = root / fname
        if p.exists():
            if fname == "package.json":
                try:
                    data[fname] = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    data[fname] = {}
            else:
                data[fname] = p.read_text(encoding="utf-8")[:2000]
    return data


async def run_quality(project: Project, commands: list[str], emit=None, max_commands: int = 6, stage: str = "quality", activity=None) -> dict:
    """Quality Engine: installs deps and runs the project's own test/lint/build commands."""
    root = Path(project.workspacePath)
    root.mkdir(parents=True, exist_ok=True)
    manifest = _manifest(root)
    results = []
    stream_no = 0
    for i, cmd in enumerate(commands[:max_commands]):
        stream_no += 1
        stream_id = f"cmd-{stage}-{i}"
        if emit:
            emit(stage, "running", f"exec: {cmd}")
        if activity:
            activity(stage, "cmd", cmd, {"command": cmd, "stream": stream_id})
        lines = []
        def on_line(line, _sid=stream_id):
            lines.append(line)
            if activity and len(lines) <= 400:
                activity(stage, "cmd_out", line.rstrip("\n"), {"command": cmd, "stream": _sid})
        res = await workspace.run_command(root, cmd, timeout=900, on_line=on_line)
        if lines and len(lines) > 400 and activity:
            activity(stage, "cmd_out", f"… ({len(lines) - 400} more lines suppressed)", {"command": cmd, "stream": stream_id})
        entry = {"command": cmd, "ok": res.ok, "code": res.code,
                 "output": (res.stdout + res.stderr).strip()[-4000:]}
        results.append(entry)
        if emit:
            emit(stage, "running", f"  exit={res.code} · {cmd}")
        if activity:
            activity(stage, "cmd", f"exit={res.code} · {cmd}", {"command": cmd, "exit": res.code, "stream": stream_id})
        if not res.ok:
            break
    passed = [r for r in results if r["ok"]]
    return {
        "detected": list(manifest.keys()),
        "results": results,
        "passed": len(passed),
        "total": len(results),
        "pass": len(results) == len(passed) and len(results) > 0,
        "message": f"{len(passed)}/{len(results)} quality commands passed",
    }


def default_quality_commands(project: Project) -> list[str]:
    root = Path(project.workspacePath)
    manifest = _manifest(root)
    cmds = []
    if "package.json" in manifest or (root / "package.json").exists():
        cmds += [
            "npm install --no-audit --no-fund",
            "npm run lint",
            "npm test",
            "npm run build",
        ]
    elif "pyproject.toml" in manifest:
        cmds = ["pip install -e .", "pytest --tb=short", "python -m build"]
    elif "requirements.txt" in manifest:
        req = root.joinpath("requirements.txt").read_text(encoding="utf-8") if root.joinpath("requirements.txt").exists() else ""
        cmds = ["pip install -r requirements.txt"]
        cmds.append("pytest --tb=short" if "pytest" in req else "python -m compileall .")
    elif (root / "Dockerfile").exists():
        cmds = ["docker build -t geez-build ."]
    return cmds


async def run_package(project: Project, emit=None, activity=None) -> dict:
    """Package Engine: produce a deployable artifact. Best-effort; never hard-fails."""
    cmds = default_quality_commands(project)
    build_cmds = [c for c in cmds if "build" in c or "install" in c or "docker" in c]
    if not build_cmds:
        build_cmds = cmds
    if not build_cmds:
        return {"pass": False, "message": "No build toolchain detected; skipping packaging.", "results": []}
    return await run_quality(project, build_cmds, emit=emit, max_commands=4, stage="package", activity=activity)
