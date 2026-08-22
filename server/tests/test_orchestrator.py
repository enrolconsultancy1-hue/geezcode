import asyncio
from unittest.mock import AsyncMock, patch

from server import storage
from server.engines import orchestrator
from server.models import Blueprint, BusinessIdea

IDEA = {
    "projectName": "Scoped",
    "oneLiner": "scope test",
    "problem": "verify user isolation",
    "targetUsers": "testers",
    "coreFeatures": ["login"],
    "businessModel": "SaaS",
    "platform": "Web App",
}


def _bp() -> Blueprint:
    return Blueprint(
        projectName="Scoped",
        summary="s",
        systemArchitecture="arch",
        coreModules=[],
        milestones=[],
        buildOrder=[],
        completeness=90,
    )


def _quality_rep(passed: bool) -> dict:
    return {"pass": passed, "message": "ok" if passed else "failed", "results": []}


def _pipeline_mocks(review_pass=True, quality_pass=True, package_pass=True):
    mocks = [
        patch.object(orchestrator.architect, "generate_blueprint", AsyncMock(return_value=_bp())),
        patch.object(orchestrator.builder, "build_project", AsyncMock(return_value={"count": 1, "mode": "test"})),
        patch.object(orchestrator.builder, "apply_fixes", AsyncMock(return_value=0)),
        patch.object(orchestrator.review, "review_project",
                     AsyncMock(return_value={"pass": review_pass, "message": "ok", "issues": [], "summary": ""})),
        patch.object(orchestrator.quality, "default_quality_commands", lambda project: ["echo ok"]),
        patch.object(orchestrator.quality, "run_quality", AsyncMock(return_value=_quality_rep(quality_pass))),
        patch.object(orchestrator.docs, "generate_docs", AsyncMock(return_value={"count": 1})),
        patch.object(orchestrator.quality, "run_package", AsyncMock(return_value=_quality_rep(package_pass))),
        patch.object(orchestrator.deploy, "generate_deploy",
                     AsyncMock(return_value={"pass": True, "flavor": "node", "files": ["Dockerfile"], "message": "deployed"})),
    ]
    for m in mocks:
        m.start()
    return mocks


def test_pipeline_scoped_to_logged_in_user():
    """A pipeline started for a logged-in user reads/writes only that user's project."""
    proj = storage.create_project("Scoped", IDEA, user_id="u-scope")
    mocks = _pipeline_mocks()
    try:
        results = asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-scope"))
    finally:
        for m in mocks:
            m.stop()

    stored = storage.get_project(proj.slug, user_id="u-scope")
    assert stored is not None
    assert stored.status == "ready"
    assert stored.pipeline["gate"]["status"] == "passed"
    assert stored.pipeline["deploy"]["status"] == "passed"
    assert results["builder"]["mode"] == "test"
    # The anonymous (unscoped) namespace must never see this project.
    assert storage.get_project(proj.slug) is None


def test_pipeline_gate_blocks_when_quality_fails():
    proj = storage.create_project("Gate", IDEA, user_id="u-gate")
    mocks = _pipeline_mocks(review_pass=True, quality_pass=False, package_pass=True)
    try:
        results = asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-gate"))
    finally:
        for m in mocks:
            m.stop()

    stored = storage.get_project(proj.slug, user_id="u-gate")
    assert stored.status == "failed"
    assert stored.pipeline["gate"]["status"] == "failed"
    assert results["quality"]["pass"] is False


def test_pipeline_gate_blocks_when_package_fails():
    proj = storage.create_project("Gate2", IDEA, user_id="u-gate2")
    mocks = _pipeline_mocks(review_pass=True, quality_pass=True, package_pass=False)
    try:
        asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-gate2"))
    finally:
        for m in mocks:
            m.stop()

    stored = storage.get_project(proj.slug, user_id="u-gate2")
    assert stored.status == "failed"
    assert stored.pipeline["gate"]["status"] == "failed"


def test_pipeline_gate_blocks_when_review_fails():
    proj = storage.create_project("Gate3", IDEA, user_id="u-gate3")
    mocks = _pipeline_mocks(review_pass=False, quality_pass=True, package_pass=True)
    try:
        asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-gate3"))
    finally:
        for m in mocks:
            m.stop()

    stored = storage.get_project(proj.slug, user_id="u-gate3")
    assert stored.status == "failed"
    assert stored.pipeline["gate"]["status"] == "failed"


def test_pipeline_gate_blocks_when_deploy_fails():
    proj = storage.create_project("Gate4", IDEA, user_id="u-gate4")
    mocks = _pipeline_mocks()
    deploy_fail = patch.object(
        orchestrator.deploy, "generate_deploy",
        AsyncMock(side_effect=RuntimeError("no docker daemon")),
    )
    deploy_fail.start()
    mocks.append(deploy_fail)
    try:
        asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-gate4"))
    finally:
        for m in mocks:
            m.stop()

    stored = storage.get_project(proj.slug, user_id="u-gate4")
    assert stored.status == "failed"
    assert stored.pipeline["gate"]["status"] == "failed"


def test_pipeline_aborts_cleanly_if_project_deleted_mid_run():
    """Deleting a project while its pipeline is running must not raise."""
    proj = storage.create_project("Del", IDEA, user_id="u-del")
    mocks = _pipeline_mocks(quality_pass=True)
    orig_get = storage.get_project
    calls = {"n": 0}

    def flaky_get(slug, user_id=None):
        calls["n"] += 1
        # First call (start of _run) returns the project; a later reload (after
        # builder) returns None to simulate mid-run deletion.
        if calls["n"] >= 2:
            return None
        return orig_get(slug, user_id)

    try:
        with patch.object(storage, "get_project", side_effect=flaky_get):
            results = asyncio.run(orchestrator.run_pipeline(proj.slug, user_id="u-del"))
    except Exception as e:
        results = None
        print(f"unexpected exception: {e}")
    finally:
        for m in mocks:
            m.stop()
    assert results is not None  # clean return, no exception


def test_pipeline_streams_activity_events():
    """Activity (agent-level) events are published per stage for the AI Activity panel."""
    proj = storage.create_project("Act", IDEA, user_id="u-act")
    mocks = _pipeline_mocks()
    received = []

    async def collect():
        q = await orchestrator.subscribe(proj.slug, user_id="u-act")
        try:
            await orchestrator.run_pipeline(proj.slug, user_id="u-act")
            # drain whatever is buffered (publishes are synchronous put_nowait)
            while True:
                try:
                    payload = q.get_nowait()
                except asyncio.QueueEmpty:
                    break
                received.append(__import__("json").loads(payload))
        finally:
            await orchestrator.unsubscribe(proj.slug, "u-act", q)
        return received

    received = asyncio.run(collect())
    for m in mocks:
        m.stop()

    events = [e for e in received if e.get("type") == "activity"]
    kinds = [e["kind"] for e in events]
    # Every stage emitted at least one step + activity entries for file writes/commands.
    assert kinds.count("step") >= 7
    assert "step" in kinds
    assert any(k in kinds for k in ("file", "cmd", "ai", "token"))


def test_user_message_channel_roundtrip():
    """Steering notes queue per project+user and drain FIFO."""
    orchestrator.push_user_message("proj-x", "u-chat", "use SQLite instead")
    orchestrator.push_user_message("proj-x", "u-chat", "keep it simple")
    orchestrator.push_user_message("proj-y", "u-chat", "other project")
    orchestrator.push_user_message("proj-x", None, "anon scope")
    try:
        assert orchestrator.take_user_messages("proj-x", "u-chat") == ["use SQLite instead", "keep it simple"]
        assert orchestrator.take_user_messages("proj-x", "u-chat") == []
        assert orchestrator.take_user_messages("proj-y", "u-chat") == ["other project"]
        assert orchestrator.take_user_messages("proj-x", None) == ["anon scope"]
        orchestrator.push_user_message("proj-x", "u-chat", "")  # blank ignored
        assert orchestrator.take_user_messages("proj-x", "u-chat") == []
    finally:
        orchestrator._INBOXES.pop(("proj-x", "u-chat"), None)
        orchestrator._INBOXES.pop(("proj-y", "u-chat"), None)
        orchestrator._INBOXES.pop(("proj-x", None), None)


def test_ask_user_returns_none_with_no_subscribers():
    """With no UI watching, the agent proceeds autonomously instead of stalling."""
    got = asyncio.run(orchestrator.ask_user("p", "u-ask", "ok to proceed?", timeout=5))
    assert got is None


def test_ask_user_receives_reply_from_ui():
    async def scenario():
        q = await orchestrator.subscribe("p2", user_id="u-ask2")
        task = asyncio.create_task(orchestrator.ask_user("p2", "u-ask2", "which db?", timeout=10))
        await asyncio.sleep(0.05)
        orchestrator.push_user_message("p2", "u-ask2", "postgres please")
        reply = await asyncio.wait_for(task, timeout=5)
        await orchestrator.unsubscribe("p2", "u-ask2", q)
        return reply

    reply = asyncio.run(scenario())
    assert reply == "postgres please"


def test_ask_user_times_out_autonomously():
    async def scenario():
        q = await orchestrator.subscribe("p3", user_id="u-ask3")
        reply = await orchestrator.ask_user("p3", "u-ask3", "hello?", timeout=1)
        await orchestrator.unsubscribe("p3", "u-ask3", q)
        return reply

    assert asyncio.run(scenario()) is None


def test_builder_prompt_includes_steering_notes():
    from server.engines import builder as B
    note = B._steering_block(["prefer FastAPI"])
    assert "prefer FastAPI" in note
    assert B._steering_block([]) == ""
    assert B._steering_block(["  ", ""]) == ""


def test_request_approval_roundtrip_and_timeout():
    async def scenario():
        q = await orchestrator.subscribe("p4", user_id="u-apr")

        task = asyncio.create_task(
            orchestrator.request_approval("p4", "u-apr", "2 files ready",
                                          [{"path": "a.ts", "mode": "create", "diff": "+x", "added": 1, "removed": 0}],
                                          timeout=10))
        await asyncio.sleep(0.05)
        orchestrator.push_decision("p4", "u-apr", {"approved": True, "rejected": ["a.ts"]})
        decision = await asyncio.wait_for(task, timeout=5)

        # A pending text message must not be consumed by the approval waiter.
        orchestrator.push_user_message("p4", "u-apr", "hello")
        got_text = orchestrator.take_user_messages("p4", "u-apr")
        await orchestrator.unsubscribe("p4", "u-apr", q)
        return decision, got_text

    decision, got_text = asyncio.run(scenario())
    assert decision["approved"] is True
    assert decision["rejected"] == ["a.ts"]
    assert got_text == ["hello"]


def test_request_approval_auto_approves_on_timeout():
    async def scenario():
        q = await orchestrator.subscribe("p5", user_id="u-apr5")
        decision = await orchestrator.request_approval("p5", "u-apr5", "approve?", [], timeout=1)
        await orchestrator.unsubscribe("p5", "u-apr5", q)
        return decision

    decision = asyncio.run(scenario())
    assert decision is not None and decision["approved"] is True and decision.get("timed_out")


def test_request_approval_none_when_no_subscribers():
    got = asyncio.run(orchestrator.request_approval("p6", None, "approve?", []))
    assert got is None


def test_builder_honors_approval_gate(tmp_path):
    """Builder pauses at the gate: rejected files are excluded, unapproved milestone skipped."""
    import json as _json

    from server.engines import builder as B
    from server.models import Project

    idea = BusinessIdea(projectName="Gate App")
    proj = Project(slug="gate-app", name="Gate App", createdAt="now", updatedAt="now",
                   workspacePath=str(tmp_path / "ws"),
                   businessIdea=idea,
                   blueprint=Blueprint(projectName="Gate App", milestones=[], buildOrder=[]))
    (tmp_path / "ws").mkdir()

    raw_ms1 = _json.dumps({"files": [
        {"path": "keep.txt", "content": "keep me"},
        {"path": "drop.txt", "content": "drop me"},
    ]})
    raw_ms2 = _json.dumps({"files": [
        {"path": "gone.txt", "content": "milestone skipped"},
    ]})

    class FakeProfile:
        builder_model = "fake-model"
        model = "fake-model"
        max_tokens = 1000

    class FakeProvider:
        profile = FakeProfile()
        n = 0

        async def stream(self, *a, **k):
            type(self).n += 1
            out = raw_ms1 if type(self).n == 1 else raw_ms2
            on_token = k.get("on_token")
            if on_token:
                on_token(out)
            return out

        def complete(self, *a, **k):
            return raw_ms2

    class Interact:
        def __init__(self):
            self.calls = []

        def drain_notes(self):
            return []

        async def ask(self, question):
            self.calls.append(("ask", question))
            return None

        async def request_approval(self, summary, files):
            self.calls.append(("approval", summary))
            # First milestone: approve but reject drop.txt; second: skip entirely.
            if len(self.calls) == 2:
                return {"approved": True, "rejected": ["drop.txt"], "text": ""}
            return {"approved": False, "rejected": [], "text": ""}

    interact = Interact()
    ms1 = {"id": "MS1", "name": "First", "objective": "o", "tasks": [],
           "filesToCreate": ["keep.txt", "drop.txt"], "definitionsOfDone": []}
    from server.models import Milestone
    ordered = [Milestone(**ms1), Milestone(id="MS2", name="Second", objective="skip me")]
    ws = tmp_path / "ws"

    with patch.object(B.providers.Provider, "from_profile_id", return_value=FakeProvider()):
        res = asyncio.run(B._ai_build(proj, FakeProvider(), ordered, ws, lambda m: None, None, None, interact))

    assert [c[0] for c in interact.calls] == ["ask", "approval", "ask", "approval"]
    assert res["mode"] == "ai-agent"
    written = {f["path"] for f in [{"path": p} for p in res["files"]]}
    assert "keep.txt" in written          # approved file was written
    assert "drop.txt" not in written      # per-file rejection honored
    assert "gone.txt" not in written      # unapproved milestone never ran
    assert (ws / "keep.txt").read_text() == "keep me"
    assert not (ws / "drop.txt").exists()
    assert not (ws / "gone.txt").exists()


def test_interaction_auto_approve_rest_latches():
    """'Approve rest' short-circuits every subsequent gate for the run."""
    async def scenario():
        q = await orchestrator.subscribe("p7", user_id="u-auto")
        try:
            inter = orchestrator.Interaction("p7", "u-auto", timeout=5)
            task = asyncio.create_task(inter.request_approval("one", [{"path": "a"}]))
            await asyncio.sleep(0.05)
            orchestrator.push_decision("p7", "u-auto",
                                       {"approved": True, "rejected": [], "auto_approve_rest": True})
            first = await asyncio.wait_for(task, timeout=5)
            return inter, first
        finally:
            await orchestrator.unsubscribe("p7", "u-auto", q)

    inter, first = asyncio.run(scenario())
    assert first is not None and first["approved"] is True
    # Next gate: no decision queued — must auto-approve via the latch, not hang.
    got = asyncio.run(inter.request_approval("two", [{"path": "b"}]))
    assert got is None
    assert inter.auto_approve is True


def test_builder_fix_loop_respects_approval_gate(tmp_path):
    """apply_fixes proposes its rewrites; unapproved fixes change nothing."""
    import json as _json

    from server.engines import builder as B
    from server.models import Project

    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    proj = Project(slug="fx", name="Fx", createdAt="n", updatedAt="n",
                   workspacePath=str(ws), businessIdea=BusinessIdea(projectName="Fx"),
                   blueprint=Blueprint(projectName="Fx"))

    raw = _json.dumps({"files": [{"path": "fix.txt", "content": "fixed!"}]})

    class P:
        builder_model = "m"
        model = "m"
        max_tokens = 1000

    class FP:
        profile = P()

        async def stream(self, *a, **k):
            ot = k.get("on_token")
            if ot:
                ot(raw)
            return raw

        def complete(self, *a, **k):
            return raw

    class Interact:
        def __init__(self, approved):
            self.approved = approved
            self.asked = False

        def drain_notes(self):
            return []

        async def ask(self, q):
            self.asked = True
            return None

        async def request_approval(self, summary, files):
            return {"approved": self.approved, "rejected": [], "text": ""}

    with patch.object(B.providers.Provider, "from_profile_id", return_value=FP()):
        denied = Interact(approved=False)
        n = asyncio.run(B.apply_fixes(proj, "review says broken", emit=None, activity=None, interact=denied))
        assert n == 0 and denied.asked is False
        assert not (ws / "fix.txt").exists()

        allowed = Interact(approved=True)
        n = asyncio.run(B.apply_fixes(proj, "review says broken", emit=None, activity=None, interact=allowed))
        assert n == 1
        assert (ws / "fix.txt").read_text() == "fixed!"


def test_builder_applies_user_edits_from_approval(tmp_path):
    """Hand-edited content in an approval decision wins over the model's output."""
    import json as _json

    from server.engines import builder as B
    from server.models import Project

    ws = tmp_path / "ws"
    ws.mkdir(parents=True)
    proj = Project(slug="ed", name="Ed", createdAt="n", updatedAt="n",
                   workspacePath=str(ws), businessIdea=BusinessIdea(projectName="Ed"),
                   blueprint=Blueprint(projectName="Ed"))

    raw = _json.dumps({"files": [{"path": "cfg.py", "content": "PORT = 8000"}]})

    class P:
        builder_model = "m"
        model = "m"
        max_tokens = 1000

    class FP:
        profile = P()

        async def stream(self, *a, **k):
            ot = k.get("on_token")
            if ot:
                ot(raw)
            return raw

        def complete(self, *a, **k):
            return raw

    class Interact:
        def drain_notes(self):
            return []

        async def ask(self, q):
            return None

        async def request_approval(self, summary, files):
            assert files[0]["new"] == "PORT = 8000"  # proposal shows the original
            return {"approved": True, "rejected": [], "text": "",
                    "edits": {"cfg.py": "PORT = 4000  # my way"}}

    with patch.object(B.providers.Provider, "from_profile_id", return_value=FP()):
        from server.models import Milestone
        res = asyncio.run(B._ai_build(proj, FP(), [Milestone(id="MS1", name="N", objective="o")],
                                      ws, lambda m: None, None, None, Interact()))
    assert res["count"] == 1
    assert (ws / "cfg.py").read_text() == "PORT = 4000  # my way"


def test_autopilot_settings_roundtrip():
    """Autopilot persists in settings.json and flows through the build endpoint's read."""
    storage.save_settings(storage.Settings(active_profile="openrouter", profiles=[], autopilot=True))
    assert storage.load_settings().autopilot is True
    storage.save_settings(storage.Settings(active_profile="openrouter", profiles=[], autopilot=False))
    assert storage.load_settings().autopilot is False
