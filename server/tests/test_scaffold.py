from pathlib import Path

from server import workspace
from server.engines import scaffold
from server.models import BusinessIdea, Project


def _project(tmp_path):
    ws = tmp_path / "gen"
    return Project(
        slug="genapp",
        name="Gen App",
        createdAt="2026-01-01T00:00:00",
        updatedAt="2026-01-01T00:00:00",
        workspacePath=str(ws),
        businessIdea=BusinessIdea(
            projectName="Gen App",
            oneLiner="Generate things",
            coreFeatures=["auth", "dashboard", "api"],
            platform="Web App",
        ),
    )


def test_scaffold_produces_expected_files(tmp_path):
    proj = _project(tmp_path)
    files = scaffold.scaffold_files(proj)
    required = {
        ".gitignore",
        ".env.example",
        "package.json",
        "backend/package.json",
        "backend/tsconfig.json",
        "backend/src/config.ts",
        "backend/src/db/client.ts",
        "backend/src/app.ts",
        "backend/src/server.ts",
        "backend/src/routes/auth.ts",
        "backend/src/routes/core.ts",
        "backend/test/smoke.test.ts",
        "frontend/package.json",
        "frontend/src/App.tsx",
        "Dockerfile",
        "docker-compose.yml",
        ".github/workflows/ci.yml",
        "README.md",
        "docs/ARCHITECTURE.md",
        "docs/API.md",
    }
    missing = required - set(files)
    assert not missing, f"missing scaffold files: {missing}"
    assert len(files) >= 38


def test_backend_imports_use_ts_specifiers(tmp_path):
    files = scaffold.scaffold_files(_project(tmp_path))
    offenders = []
    for rel, content in files.items():
        if not (rel.startswith("backend/") and rel.endswith((".ts", ".tsx"))):
            continue
        for line in content.splitlines():
            s = line.strip()
            if s.startswith("import ") and ("from './" in s or "from '../" in s) and "'" in s:
                if not any(x in s for x in (".ts'", ".tsx'")):
                    offenders.append(f"{rel}: {s}")
    assert not offenders, f"non-.ts relative imports: {offenders}"


def test_smoke_test_is_kill_safe(tmp_path):
    files = scaffold.scaffold_files(_project(tmp_path))
    smoke = files["backend/test/smoke.test.ts"]
    assert "closeAllConnections" in smoke
    assert "timeout: 30000" in smoke
    assert "keepalive: false" in smoke


def test_client_bootstraps_schema(tmp_path):
    files = scaffold.scaffold_files(_project(tmp_path))
    assert "CREATE TABLE IF NOT EXISTS users" in files["backend/src/db/client.ts"]


def test_config_fails_fast_in_production(tmp_path):
    files = scaffold.scaffold_files(_project(tmp_path))
    cfg = files["backend/src/config.ts"]
    assert "Refusing to boot in production" in cfg
    assert "CHANGE_ME" in cfg
    assert "CORS_ORIGIN" in cfg


def test_app_has_rate_limiter(tmp_path):
    files = scaffold.scaffold_files(_project(tmp_path))
    assert "rateLimit" in files["backend/src/app.ts"]


def test_scaffold_files_written_to_workspace(tmp_path):
    proj = _project(tmp_path)
    files = scaffold.scaffold_files(proj)
    ws = Path(proj.workspacePath)
    for rel, content in list(files.items())[:10]:
        workspace.write_file(ws, rel, content)
    tree = workspace.build_tree(ws)
    assert any(n["name"] == "package.json" for n in tree)
