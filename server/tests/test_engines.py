import asyncio
import json
from pathlib import Path

from server.engines import architect, builder, docs, quality
from server.models import Blueprint, BusinessIdea, CoreModule, Milestone, Project


def _idea(name="Tester") -> BusinessIdea:
    return BusinessIdea(
        projectName=name,
        oneLiner="Test the engines",
        problem="Need coverage",
        targetUsers="developers",
        coreFeatures=["auth", "dashboard"],
        businessModel="SaaS",
        platform="Web App",
    )


def _project(tmp_path, files=None) -> Project:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    for rel, content in (files or {}).items():
        p = ws / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return Project(
        slug="tester",
        name="Tester",
        createdAt="now",
        updatedAt="now",
        workspacePath=str(ws),
        businessIdea=_idea(),
    )


def _bp() -> Blueprint:
    return Blueprint(
        projectName="Tester",
        summary="s",
        systemArchitecture="arch",
        dataFlow="flow",
        directoryStructure="tree",
        techStack={"frontend": "react"},
        coreModules=[CoreModule(id="m1", name="Module 1", purpose="p", files=["src/App.tsx"])],
        milestones=[Milestone(id="m1", name="Module 1", objective="o", filesToCreate=["src/App.tsx"])],
        buildOrder=["m1"],
        completeness=90,
    )


# ── architect ──
def test_offline_blueprint_is_complete():
    bp = architect.offline_blueprint(_idea())
    assert bp.projectName == "Tester"
    assert bp.completeness >= 80
    assert len(bp.coreModules) >= 4
    assert len(bp.milestones) >= 4
    assert len(bp.buildOrder) >= 1


def test_blueprint_heal_uses_defaults_for_partial_ai_output():
    data = {"projectName": "Tester", "systemArchitecture": "arch", "summary": "sum"}
    bp = architect._parse_blueprint(data, _idea(), generated_by="test")
    assert bp.systemArchitecture == "arch"
    assert bp.summary == "sum"
    assert bp.generatedBy == "test"
    # defaults fill the gaps (core modules + milestones exist)
    assert len(bp.coreModules) >= 4
    assert len(bp.milestones) >= 4


# ── builder ──
def test_builder_offline_scaffold_writes_files(tmp_path):
    proj = _project(tmp_path)
    proj.blueprint = _bp()
    res = asyncio.run(builder.build_project(proj))
    assert res["mode"] == "offline-scaffold"
    assert res["count"] > 0
    root = Path(proj.workspacePath)
    assert (root / "package.json").exists()
    assert (root / "frontend" / "src" / "App.tsx").exists()


def test_extract_file_list_dedupes_and_caps():
    raw = json.dumps([
        {"path": "a.ts", "content": "1"},
        {"path": "a.ts", "content": "2"},
        {"path": "b.ts", "content": "3"},
    ])
    files = builder._extract_file_list(raw)
    assert [f["path"] for f in files] == ["a.ts", "b.ts"]


def test_repo_state_previews_files(tmp_path):
    proj = _project(tmp_path, files={"src/app.ts": "export const x = 1;\n"})
    state = builder._repo_state(Path(proj.workspacePath))
    assert "src/app.ts" in state
    assert "export const x" in state


# ── quality ──
def test_default_quality_commands_detect_node(tmp_path):
    proj = _project(tmp_path, files={"package.json": '{"scripts": {}}'})
    cmds = quality.default_quality_commands(proj)
    assert any("npm" in c for c in cmds)
    assert any("lint" in c or "test" in c or "build" in c for c in cmds)


def test_default_quality_commands_detect_python(tmp_path):
    proj = _project(tmp_path, files={"requirements.txt": "fastapi\npytest\n"})
    cmds = quality.default_quality_commands(proj)
    assert any("pip" in c for c in cmds)
    assert any("pytest" in c for c in cmds)


def test_run_quality_reports_results(tmp_path):
    proj = _project(tmp_path, files={"package.json": "{}"})
    res = asyncio.run(quality.run_quality(proj, ["echo ok"], max_commands=1))
    assert res["pass"] is True
    assert res["passed"] == 1
    assert res["results"][0]["command"] == "echo ok"


# ── docs ──
def test_offline_docs_writes_readme(tmp_path):
    proj = _project(tmp_path)
    proj.blueprint = _bp()
    res = docs._offline_docs(proj)
    assert res["mode"] == "derived"
    assert any("README" in f for f in res["files"])
    assert (Path(proj.workspacePath) / "README.md").exists()


def test_extract_docs_parses_files_list():
    raw = json.dumps({"files": [{"path": "docs/API.md", "content": "# API"}, {"path": "README.md", "content": "# README"}]})
    files = docs._extract_docs(raw)
    assert files["docs/API.md"] == "# API"
    assert files["README.md"] == "# README"
