
import pytest

from server import workspace


@pytest.fixture()
def base(tmp_path):
    return tmp_path / "ws"


def test_safe_resolve_rejects_traversal(base):
    (base).mkdir(parents=True, exist_ok=True)
    assert workspace.safe_resolve(base, "../../etc/passwd") is None
    assert workspace.safe_resolve(base, "..\\..\\windows") is None
    assert workspace.safe_resolve(base, "a/../../../evil") is None
    inside = workspace.safe_resolve(base, "src/app.ts")
    assert inside is not None
    assert base in inside.parents


def test_write_read_roundtrip(base):
    p = workspace.write_file(base, "src/util.ts", "export const x = 1;")
    assert p.exists()
    assert workspace.read_file(base, "src/util.ts") == "export const x = 1;"


def test_write_file_rejects_escape(base):
    with pytest.raises(PermissionError):
        workspace.write_file(base, "../../escape.txt", "nope")


def test_create_and_delete_entries(base):
    workspace.create_entry(base, "pages", "dir")
    workspace.create_entry(base, "pages/Home.tsx", "file")
    assert workspace.read_file(base, "pages/Home.tsx") == ""
    workspace.delete_entry(base, "pages")
    assert not (base / "pages").exists()


def test_build_tree_ignores_node_modules(base):
    workspace.write_file(base, "package.json", "{}")
    workspace.create_entry(base, "node_modules/x", "file")
    workspace.create_entry(base, "dist/bundle.js", "file")
    tree = workspace.build_tree(base)
    names = [n["name"] for n in tree]
    assert "node_modules" not in names
    assert "dist" not in names
    assert "package.json" in names


def test_run_command_powershell_echo(base):
    import asyncio

    res = asyncio.run(workspace.run_command(base, "echo hi"))
    assert res.ok
    assert "hi" in (res.stdout or "")


def test_export_import_roundtrip_preserves_files(base):
    files = {
        "package.json": '{"name": "x"}',
        "backend/src/config.ts": "export const port = 4000;",
        "docs/ARCHITECTURE.md": "# Arch",
        ".env.example": "PORT=4000",
    }
    for rel, content in files.items():
        workspace.write_file(base, rel, content)
    workspace.write_file(base, "node_modules/ignored/x.js", "skip me")
    workspace.write_file(base, "dist/bundle.js", "skip me too")

    payload = workspace.export_workspace(base)

    import base64
    import io
    import zipfile

    raw = base64.b64decode(payload)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = set(zf.namelist())
    assert "package.json" in names
    assert "backend/src/config.ts" in names
    assert "docs/ARCHITECTURE.md" in names
    assert ".env.example" in names
    # ignored dirs never ship
    assert not any(n.startswith("node_modules/") for n in names)
    assert not any(n.startswith("dist/") for n in names)


def test_import_workspace_materializes_files(base):
    src = base / "src"
    workspace.write_file(src, "app.ts", "export const a = 1;")
    workspace.write_file(src, "util.ts", "export const b = 2;")
    payload = workspace.export_workspace(src)

    dest = base / "dest"
    count = workspace.import_workspace(dest, payload)
    assert count == 2
    assert workspace.read_file(dest, "app.ts") == "export const a = 1;"
    assert workspace.read_file(dest, "util.ts") == "export const b = 2;"


def test_import_workspace_rejects_path_escape(base):
    import base64
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ok.ts", "fine")
        zf.writestr("../escape.ts", "bad")
    payload = base64.b64encode(buf.getvalue()).decode("ascii")

    count = workspace.import_workspace(base, payload)
    # escape is skipped; only the safe member is written
    assert count == 1
    assert (base / "ok.ts").exists()
    assert not (base.parent / "escape.ts").exists()
