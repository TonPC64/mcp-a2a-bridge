from types import SimpleNamespace

from mcp_a2a_bridge.activity_store import SQLiteActivityStore
from mcp_a2a_bridge.activity_writer import ActivityWriter, build_activity_writer


def test_writer_records_a_bounded_inbound_task_lifecycle(tmp_path):
    store = SQLiteActivityStore(tmp_path / "activity.sqlite3")
    writer = ActivityWriter("codex-co-developer", store=store)

    writer.record("task-1", source="copilot", state="working", text="x" * 600)
    writer.record("task-1", source="copilot", state="completed", text="done")

    assert store.get("task-1") == {
        "id": "task-1",
        "agent": "codex-co-developer",
        "source": "copilot",
        "destination": "codex-co-developer",
        "kind": "a2a_receive",
        "state": "completed",
        "text": "done",
        "created_at": store.get("task-1")["created_at"],
        "updated_at": store.get("task-1")["updated_at"],
    }


def test_writer_isolates_database_failures():
    class BrokenStore:
        def upsert(self, entry):
            raise OSError("disk unavailable")

    writer = ActivityWriter("claude-reviewer", store=BrokenStore())

    writer.record("task-1", source="remote", state="failed", text="failure")


def test_opt_in_writer_uses_safe_default_and_env_source(monkeypatch, tmp_path):
    monkeypatch.delenv("A2A_BRIDGE_DASHBOARD", raising=False)
    assert build_activity_writer("copilot") is None

    monkeypatch.setenv("A2A_BRIDGE_DASHBOARD", "1")
    monkeypatch.setenv("A2A_BRIDGE_ACTIVITY_DB", str(tmp_path / "activity.sqlite3"))
    monkeypatch.setenv("A2A_BRIDGE_ACTIVITY_SOURCE", "a" * 600)
    writer = build_activity_writer("copilot")
    assert writer is not None
    writer.record("task-1", source=writer.default_source, state="working", text="hi")

    row = SQLiteActivityStore(tmp_path / "activity.sqlite3").get("task-1")
    assert row["source"] == "a" * 256


def test_writer_uses_remote_for_an_unknown_context_peer(tmp_path):
    writer = ActivityWriter("copilot", store=SQLiteActivityStore(tmp_path / "activity.sqlite3"))

    assert writer.source_for(SimpleNamespace(call_context=SimpleNamespace())) == "remote"


def test_writer_prefers_authenticated_user_then_header_then_default(monkeypatch, tmp_path):
    monkeypatch.setenv("A2A_BRIDGE_ACTIVITY_SOURCE", "fallback")
    writer = ActivityWriter("copilot", store=SQLiteActivityStore(tmp_path / "activity.sqlite3"))
    user = SimpleNamespace(is_authenticated=False, user_name="verified")
    call_context = SimpleNamespace(user=user, state={"headers": {"x-a2a-source": " claude "}})
    context = SimpleNamespace(call_context=call_context)

    assert writer.source_for(context) == "claude"
    user.is_authenticated = True
    assert writer.source_for(context) == "verified"
    user.is_authenticated = False
    for value in (None, "", "   ", 42):
        call_context.state["headers"]["x-a2a-source"] = value
        assert writer.source_for(context) == "fallback"
    call_context.state = {}
    assert writer.source_for(context) == "fallback"
    call_context.state = {"headers": {"x-a2a-source": "x" * 300}}
    assert writer.source_for(context) == "x" * 256
    del call_context.user
    assert writer.source_for(context) == "x" * 256
