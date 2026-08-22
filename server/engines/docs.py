from __future__ import annotations

from pathlib import Path

from .. import providers, workspace
from ..models import Project
from . import prompts, scaffold


async def generate_docs(project: Project, emit=None, activity=None) -> dict:
    """Docs Engine: produces production documentation. Uses AI when available,
    otherwise derives robust docs from the blueprint deterministically."""
    ws = Path(project.workspacePath)
    ws.mkdir(parents=True, exist_ok=True)
    bp = project.blueprint

    try:
        provider = providers.Provider.from_profile_id(project.provider)
        model = getattr(provider.profile, "builder_model", None) or provider.profile.model
    except providers.NoProviderError:
        provider = None

    if provider is None or not bp:
        if activity:
            activity("docs", "step", "No AI provider configured — deriving docs from the blueprint.")
        return _offline_docs(project)

    from .builder import _blueprint_excerpt

    tree = workspace.build_tree(ws)
    def _lines(nodes, prefix=""):
        out = []
        for n in nodes:
            out.append(prefix + n["name"] + ("/" if n["type"] == "dir" else ""))
            if n.get("children"):
                out += _lines(n["children"], prefix + "  ")
        return out

    tree_text = "\n".join(_lines(tree)) or "(empty)"
    user = prompts.DOCS_USER.format(blueprint=_blueprint_excerpt(bp), tree=tree_text)
    try:
        stream_id = "token-docs"
        if activity:
            activity("docs", "ai", f"Calling {model} to write documentation…", {"model": model, "stream": stream_id})
        buf = []
        def on_token(chunk):
            buf.append(chunk)
            if activity and sum(len(c) for c in buf) >= 200:
                activity("docs", "token", "".join(buf), {"model": model, "stream": stream_id})
                buf.clear()
        try:
            raw = await provider.stream(
                prompts.DOCS_SYSTEM, user, model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 4096, 32000),
                on_token=on_token,
            )
        except providers.ProviderError:
            raw = provider.complete(
                prompts.DOCS_SYSTEM, user, model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 4096, 32000))
        if buf:
            activity("docs", "token", "".join(buf), {"model": model, "stream": stream_id})
            buf.clear()
        files = _extract_docs(raw)
        if files:
            for path, content in files.items():
                try:
                    workspace.write_file(ws, path, content)
                except Exception:
                    continue
            if emit:
                emit("docs", "running", f"wrote {len(files)} doc files (AI)")
            if activity:
                activity("docs", "file", f"Wrote {len(files)} doc files (AI)", {"count": len(files)})
            return {"count": len(files), "files": list(files.keys()), "mode": "ai"}
    except providers.ProviderError as e:
        if emit:
            emit("docs", "running", f"AI docs failed ({e}); using derived docs")
        if activity:
            activity("docs", "step", f"AI docs failed ({e}); using derived docs")
    return _offline_docs(project)


def _extract_docs(raw: str) -> dict:
    files = {}
    data = providers.extract_json(raw)
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("path") and "content" in item:
                files[str(item["path"])] = str(item["content"])
    elif isinstance(data, dict):
        if isinstance(data.get("files"), list):
            for item in data["files"]:
                if isinstance(item, dict) and item.get("path") and "content" in item:
                    files[str(item["path"])] = str(item["content"])
    return files


def _offline_docs(project: Project) -> dict:
    ws = Path(project.workspacePath)
    files = scaffold.scaffold_files(project)
    targets = {k: v for k, v in files.items() if k.startswith("README.md") or k.startswith("docs/")}
    written = []
    for rel, content in targets.items():
        try:
            workspace.write_file(ws, rel, content)
            written.append(rel)
        except Exception:
            continue
    return {"count": len(written), "files": written, "mode": "derived"}
