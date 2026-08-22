
from server import workspace
from server.engines import review
from server.models import BusinessIdea, Project


def _project(base) -> Project:
    return Project(
        slug="test",
        name="Test",
        createdAt="2026-01-01T00:00:00",
        updatedAt="2026-01-01T00:00:00",
        workspacePath=str(base),
        businessIdea=BusinessIdea(projectName="Test"),
    )


def _write(base, rel, content):
    workspace.write_file(base, rel, content)
    return base


def test_no_false_positive_on_js_spread(tmp_path):
    base = _write(tmp_path, "frontend/src/App.tsx", "export const a = [...prev];\nconst b = x.slice(0, ...);\n")
    issues = review.quick_checks(_project(base))
    assert all("placeholder" not in str(i.get("issue", "")).lower() for i in issues)


def test_placeholder_todo_detected(tmp_path):
    base = _write(tmp_path, "src/util.ts", "// TODO: implement\nfunction x() {}\n")
    issues = review.quick_checks(_project(base))
    assert any("TODO" in str(i.get("issue", "")) for i in issues)


def test_unbalanced_braces_caught(tmp_path):
    base = _write(tmp_path, "src/broken.ts", "function x() { return 1;\n")
    issues = review.quick_checks(_project(base))
    assert any("braces" in str(i.get("issue", "")).lower() for i in issues)


def test_python_syntax_error_caught(tmp_path):
    base = _write(tmp_path, "app.py", "def broken(:\n    pass\n")
    issues = review.quick_checks(_project(base))
    assert any("syntax" in str(i.get("issue", "")).lower() for i in issues)
