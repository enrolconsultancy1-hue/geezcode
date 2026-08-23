from __future__ import annotations

import asyncio
import base64
import io
import os
import subprocess
import zipfile
from pathlib import Path

from .models import CommandResult

IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", ".next", ".cache", ".idea", "target"}
IGNORE_EXT = {".pyc", ".pyo", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".woff", ".woff2", ".ttf"}


def safe_resolve(base: Path, rel: str) -> Path | None:
    """Resolve a relative path inside workspace, rejecting traversal escapes."""
    base = base.resolve()
    rel = rel.replace("\\", "/")
    p = (base / rel).resolve()
    if not (p == base or base in p.parents):
        return None
    return p


def build_tree(base: Path, prefix: str = "") -> list[dict]:
    if not base.exists():
        return []
    nodes = []
    for child in sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if child.name in IGNORE_DIRS:
            continue
        rel = child.name if not prefix else f"{prefix}/{child.name}"
        if child.is_dir():
            nodes.append({
                "type": "dir",
                "name": child.name,
                "path": rel.replace("\\", "/"),
                "children": build_tree(child, rel),
            })
        else:
            if child.suffix.lower() in IGNORE_EXT:
                continue
            nodes.append({
                "type": "file",
                "name": child.name,
                "path": rel.replace("\\", "/"),
            })
    return nodes


def read_file(base: Path, rel: str) -> str:
    p = safe_resolve(base, rel)
    if not p or not p.is_file():
        raise FileNotFoundError(rel)
    try:
        return p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"[binary file: {rel}]"


def write_file(base: Path, rel: str, content: str) -> Path:
    p = safe_resolve(base, rel)
    if not p:
        raise PermissionError(f"Path escapes workspace: {rel}")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def create_entry(base: Path, rel: str, entry_type: str) -> Path:
    p = safe_resolve(base, rel)
    if not p:
        raise PermissionError(f"Path escapes workspace: {rel}")
    if entry_type == "dir":
        p.mkdir(parents=True, exist_ok=True)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.touch()
    return p


def delete_entry(base: Path, rel: str) -> None:
    p = safe_resolve(base, rel)
    if not p:
        raise PermissionError(f"Path escapes workspace: {rel}")
    if p.is_dir():
        import shutil
        shutil.rmtree(p, ignore_errors=True)
    else:
        p.unlink(missing_ok=True)


def list_files(base: Path) -> list[str]:
    if not base.exists():
        return []
    out = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in files:
            if f.endswith(tuple(IGNORE_EXT)):
                continue
            full = Path(root) / f
            rel = full.relative_to(base).as_posix()
            out.append(rel)
    return sorted(out)


def export_workspace(base: Path) -> str:
    """Bundle a workspace into a base64-encoded zip so exports stay one portable payload."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in list_files(base):
            p = safe_resolve(base, rel)
            if not p or not p.is_file():
                continue
            try:
                zf.write(p, rel)
            except Exception:
                continue
    return base64.b64encode(buf.getvalue()).decode("ascii")


def import_workspace(base: Path, payload: str) -> int:
    """Materialize a base64-encoded zip back into the workspace. Returns file count."""
    if not payload:
        return 0
    try:
        raw = base64.b64decode(payload)
        count = 0
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for member in zf.infolist():
                rel = member.filename.replace("\\", "/")
                if rel.endswith("/") or member.is_dir():
                    continue
                p = safe_resolve(base, rel)
                if not p:
                    continue
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(zf.read(member))
                count += 1
        return count
    except Exception:
        return 0


async def run_command(
    cwd: Path,
    cmd: str,
    *,
    timeout: float = 600,
    env_extra: dict | None = None,
    on_line=None,
) -> CommandResult:
    """Run a shell command in a workspace. On Windows shells through PowerShell."""
    if not cwd.exists():
        cwd.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    if os.name == "nt":
        argv = ["powershell", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]
    else:
        argv = ["/bin/sh", "-c", cmd]
    proc = subprocess.Popen(
        argv,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=False,
    )
    out_buf, err_buf = [], []

    async def pump(stream, sink, lines):
        while True:
            chunk = await asyncio.to_thread(stream.readline)
            if not chunk:
                break
            text = chunk.decode("utf-8", errors="replace")
            sink.append(text)
            if on_line:
                lines.append(text)

    lines = []
    try:
        await asyncio.wait_for(
            asyncio.gather(
                pump(proc.stdout, out_buf, lines),
                pump(proc.stderr, err_buf, lines),
            ),
            timeout=timeout,
        )
        code = proc.wait()
    except asyncio.TimeoutError:
        proc.kill()
        code = -1
        out_buf.append(f"\n[geezcodE] command timed out after {timeout}s")
    return CommandResult(
        ok=(code == 0),
        stdout="".join(out_buf),
        stderr="".join(err_buf),
        code=code,
    )
