from pathlib import Path

from server import storage
from server.models import BusinessIdea


def _idea(name="Test App"):
    return BusinessIdea(
        projectName=name,
        oneLiner="A test app",
        problem="Test the pipeline",
        targetUsers="QA bots",
        coreFeatures=["feature a", "feature b"],
        platform="Web App",
    )


def test_slug_created_and_unique():
    p1 = storage.create_project("My App", {"projectName": "My App"})
    p2 = storage.create_project("My App", {"projectName": "My App"})
    assert p1.slug == "my-app"
    assert p2.slug == "my-app-2"
    assert p1.workspacePath != p2.workspacePath


def test_project_roundtrip_and_delete():
    p = storage.create_project("Roundtrip", {"projectName": "Roundtrip"})
    got = storage.get_project(p.slug)
    assert got is not None
    assert got.name == "Roundtrip"
    assert got.status == "idea"
    storage.delete_project(p.slug)
    assert storage.get_project(p.slug) is None
    assert not Path(p.workspacePath).exists()


def test_update_pipeline_sets_overall_status():
    p = storage.create_project("Pipeline", {"projectName": "Pipeline"})
    storage.update_pipeline(p.slug, "architect", "running", {})
    assert storage.get_project(p.slug).status == "building"
    storage.update_pipeline(p.slug, "architect", "passed", {})
    storage.update_pipeline(p.slug, "gate", "passed", {})
    assert storage.get_project(p.slug).status == "ready"


def test_settings_defaults_and_save():
    s = storage.load_settings()
    assert s.active_profile == "openrouter"
    assert len(s.profiles) >= 5
    s.active_profile = "anthropic"
    storage.save_settings(s)
    again = storage.load_settings()
    assert again.active_profile == "anthropic"


def test_idea_with_dict_and_features():
    idea = _idea()
    assert idea.coreFeatures == ["feature a", "feature b"]


def test_reconcile_marks_running_pipelines_interrupted():
    p = storage.create_project("Recover", {"projectName": "Recover"}, user_id="u-recover")
    storage.update_pipeline(p.slug, "architect", "running", {"message": "started"}, user_id="u-recover")
    storage.update_pipeline(p.slug, "builder", "running", {"message": "mid-build"}, user_id="u-recover")
    assert storage.get_project(p.slug, user_id="u-recover").status == "building"

    fixed = storage.reconcile_stale_pipelines()
    assert fixed == 1
    got = storage.get_project(p.slug, user_id="u-recover")
    assert got.status == "failed"
    assert got.pipeline["architect"]["status"] == "failed"
    assert got.pipeline["builder"]["status"] == "failed"
    assert "restart" in (got.pipeline["builder"]["detail"].get("message") or "")

    # a second call reconciles nothing new
    assert storage.reconcile_stale_pipelines() == 0
