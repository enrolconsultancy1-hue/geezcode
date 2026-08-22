
from fastapi.testclient import TestClient

from server import storage
from server.main import app

client = TestClient(app)

IDEA = {
    "projectName": "Smoke",
    "oneLiner": "API smoke app",
    "problem": "verify endpoints",
    "targetUsers": "testers",
    "coreFeatures": ["login", "notes"],
    "businessModel": "SaaS",
    "platform": "Web App",
}


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_create_and_list_projects():
    r = client.post("/api/projects", json={"name": "Smoke App", "businessIdea": IDEA})
    assert r.status_code == 200
    slug = r.json()["project"]["slug"]
    assert slug == "smoke-app"
    listing = client.get("/api/projects").json()["projects"]
    assert any(p["slug"] == slug for p in listing)


def test_idea_update_resets_pipeline():
    client.post("/api/projects", json={"name": "Reset Me", "businessIdea": IDEA})
    r = client.post("/api/projects/reset-me/idea", json={**IDEA, "projectName": "Reset Me"})
    assert r.status_code == 200
    body = r.json()["project"]
    assert body["status"] == "idea"
    assert body["blueprint"] is None


def test_architect_offline_produces_blueprint():
    client.post("/api/projects", json={"name": "Arch", "businessIdea": IDEA})
    r = client.post("/api/projects/arch/architect")
    assert r.status_code == 200
    bp = r.json()["blueprint"]
    assert bp["completeness"] >= 80
    assert len(bp["coreModules"]) >= 4
    assert len(bp["milestones"]) >= 4
    got = client.get("/api/projects/arch/blueprint").json()
    assert got["ok"] is True


def test_build_requires_blueprint_first():
    client.post("/api/projects", json={"name": "No Blueprint", "businessIdea": IDEA})
    r = client.post("/api/projects/no-blueprint/build")
    assert r.status_code == 400


def test_write_file_blocks_path_traversal():
    client.post("/api/projects", json={"name": "Safe", "businessIdea": IDEA})
    r = client.put("/api/projects/safe/file", json={"path": "../../escape.txt", "content": "x"})
    assert r.status_code == 400


def test_read_file_404():
    client.post("/api/projects", json={"name": "Missing", "businessIdea": IDEA})
    r = client.get("/api/projects/missing/file?path=does/not/exist.ts")
    assert r.status_code == 404


def test_delete_project():
    client.post("/api/projects", json={"name": "Bye", "businessIdea": IDEA})
    r = client.delete("/api/projects/bye")
    assert r.status_code == 200
    assert client.get("/api/projects/bye").status_code == 404


def test_unknown_project_404():
    assert client.get("/api/projects/nope").status_code == 404


def test_settings_never_leak_key_and_preserve_on_save():
    # save a real key
    profiles = [
        {
            "id": "openrouter",
            "label": "OpenRouter",
            "kind": "openai",
            "base_url": "https://openrouter.ai/api/v1",
            "model": "m",
            "api_key": "sk-live-12345",
            "max_tokens": 16000,
            "temperature": 0.3,
        }
    ]
    r = client.post("/api/settings", json={"active_profile": "openrouter", "profiles": profiles})
    assert r.status_code == 200
    stored = storage.load_settings().profiles[0]["api_key"]
    assert stored == "sk-live-12345"

    # GET must never return the real key
    got = client.get("/api/settings").json()
    assert got["settings"]["profiles"][0]["api_key"] == "••••••••"
    assert got["profiles"][0]["api_key"] == "••••••••"

    # frontend round-trip: masked key posted back -> stored key preserved
    masked = client.get("/api/settings").json()["profiles"]
    r2 = client.post("/api/settings", json={"active_profile": "openrouter", "profiles": masked})
    assert r2.status_code == 200
    assert storage.load_settings().profiles[0]["api_key"] == "sk-live-12345"

    # user replaces the key -> new key stored
    masked[0]["api_key"] = "sk-new-999"
    client.post("/api/settings", json={"active_profile": "openrouter", "profiles": masked})
    assert storage.load_settings().profiles[0]["api_key"] == "sk-new-999"


def test_run_command_in_workspace():
    client.post("/api/projects", json={"name": "Exec", "businessIdea": IDEA})
    r = client.post("/api/projects/exec/run", json={"command": "echo hello-from-geez"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert "hello-from-geez" in (r.json().get("stdout") or "")


def test_pipeline_ws_snapshot():
    client.post("/api/projects", json={"name": "Ws", "businessIdea": IDEA})
    with client.websocket_connect("/ws/pipeline/ws") as ws:
        snapshot = ws.receive_json()
    assert snapshot["type"] == "snapshot"


def test_export_import_roundtrip_includes_workspace_files():
    client.post("/api/projects", json={"name": "Roundtrip", "businessIdea": IDEA})
    r = client.post("/api/projects/roundtrip/architect")
    assert r.status_code == 200
    # write a generated file into the workspace
    r = client.put("/api/projects/roundtrip/file", json={"path": "src/app.ts", "content": "export const x = 1;"})
    assert r.status_code == 200

    exported = client.get("/api/projects/roundtrip/export").json()["project"]
    assert exported["workspaceFiles"], "export must bundle workspace files"

    imported = client.post("/api/projects/import", json={"project": exported}).json()["project"]
    assert imported["name"] == "Roundtrip"
    assert imported["status"] == "architected"

    got = client.get(f"/api/projects/{imported['slug']}/file?path=src/app.ts").json()
    assert got["content"] == "export const x = 1;"
