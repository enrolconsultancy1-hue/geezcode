import asyncio
import zipfile
from pathlib import Path

from server.engines import deploy
from server.models import BusinessIdea, Project


def _project(tmp_path: Path, slug="shipit", files: dict | None = None) -> Project:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    for rel, content in (files or {}).items():
        p = ws / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return Project(
        slug=slug,
        name="ShipIt",
        createdAt="now",
        updatedAt="now",
        workspacePath=str(ws),
        businessIdea=BusinessIdea(projectName="ShipIt"),
    )


def _deploy(proj: Project) -> dict:
    return asyncio.run(deploy.generate_deploy(proj))


def test_deploy_node_detects_flavor_and_writes_assets(tmp_path):
    proj = _project(tmp_path, files={"package.json": '{"scripts": {"start": "node src/index.js"}}'})
    rep = _deploy(proj)
    assert rep["pass"] is True
    assert rep["flavor"] == "node"

    root = Path(proj.workspacePath)
    assert (root / "Dockerfile").exists()
    assert "FROM node" in (root / "Dockerfile").read_text(encoding="utf-8")
    assert (root / "deploy" / "docker-compose.yml").exists()
    assert (root / "deploy" / "DEPLOY.md").exists()
    assert (root / "deploy" / "bundle.zip").exists()


def test_deploy_bundle_excludes_ignored_dirs(tmp_path):
    proj = _project(tmp_path, files={
        "package.json": "{}",
        "src/index.js": "console.log(1)",
        "node_modules/foo/index.js": "ignored",
    })
    _deploy(proj)
    bundle = Path(proj.workspacePath) / "deploy" / "bundle.zip"
    with zipfile.ZipFile(bundle) as zf:
        names = zf.namelist()
    assert "src/index.js" in names
    assert not any(n.startswith("node_modules") for n in names)
    # deploy assets themselves are excluded to avoid recursion
    assert not any(n.startswith("deploy/") for n in names)


def test_deploy_python_flavor(tmp_path):
    proj = _project(tmp_path, files={"requirements.txt": "fastapi\n"})
    rep = _deploy(proj)
    assert rep["flavor"] == "python"
    dockerfile = (Path(proj.workspacePath) / "Dockerfile").read_text(encoding="utf-8")
    assert "python" in dockerfile


def test_deploy_keeps_existing_dockerfile(tmp_path):
    proj = _project(tmp_path, files={"Dockerfile": "# custom\n"})
    rep = _deploy(proj)
    assert rep["flavor"] == "docker"
    assert (Path(proj.workspacePath) / "Dockerfile").read_text(encoding="utf-8") == "# custom\n"
