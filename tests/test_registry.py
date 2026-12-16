import pytest
from a2a.types import AgentCard

from mcp_a2a_bridge.config import AgentEntry, Registry, load_registry
from mcp_a2a_bridge.registry import (
    AgentRegistry,
    AgentUnreachableError,
    UnknownAgentError,
)


def make_card(name: str) -> AgentCard:
    return AgentCard(name=name, description="d", version="1.0.0")


def registry_with(**agents: str) -> Registry:
    return Registry(
        path=None,
        agents={n: AgentEntry(name=n, url=u, headers={}) for n, u in agents.items()},
    )


async def test_card_is_fetched_once_and_cached():
    calls = []

    async def fetch(entry):
        calls.append(entry.name)
        return make_card(entry.name)

    reg = AgentRegistry(registry_with(planner="http://x"), fetch_card=fetch)
    first = await reg.card("planner")
    second = await reg.card("planner")

    assert first.name == "planner"
    assert second is first
    assert calls == ["planner"]


async def test_refresh_refetches():
    calls = []

    async def fetch(entry):
        calls.append(entry.name)
        return make_card(entry.name)

    reg = AgentRegistry(registry_with(planner="http://x"), fetch_card=fetch)
    await reg.card("planner")
    await reg.resolve_all(refresh=True)
    assert calls == ["planner", "planner"]


def test_unknown_agent_lists_valid_names():
    reg = AgentRegistry(registry_with(planner="http://x", other="http://y"))
    with pytest.raises(UnknownAgentError) as exc:
        reg.entry("nope")
    assert "planner" in str(exc.value)
    assert "other" in str(exc.value)


async def test_unreachable_agent_raises_with_url_and_cause():
    async def fetch(entry):
        raise RuntimeError("connection refused")

    reg = AgentRegistry(registry_with(planner="http://localhost:9001"), fetch_card=fetch)
    with pytest.raises(AgentUnreachableError) as exc:
        await reg.card("planner")
    assert "http://localhost:9001" in str(exc.value)
    assert "connection refused" in str(exc.value)


async def test_resolve_all_reports_failures_without_raising():
    async def fetch(entry):
        if entry.name == "bad":
            raise RuntimeError("boom")
        return make_card(entry.name)

    reg = AgentRegistry(registry_with(good="http://x", bad="http://y"), fetch_card=fetch)
    resolved = {r.entry.name: r for r in await reg.resolve_all()}

    assert resolved["good"].reachable is True
    assert resolved["good"].error is None
    assert resolved["bad"].reachable is False
    assert "boom" in resolved["bad"].error


async def test_add_persists_only_after_successful_resolution(tmp_path):
    path = tmp_path / "agents.json"

    async def fetch(entry):
        return make_card(entry.name)

    reg = AgentRegistry(Registry(path=path, agents={}), fetch_card=fetch)
    await reg.add("planner", "http://localhost:9001/", None, persist=True)

    assert load_registry(path).agents["planner"].url == "http://localhost:9001"
    assert reg.names() == ["planner"]


async def test_add_does_not_persist_unreachable_agent(tmp_path):
    path = tmp_path / "agents.json"

    async def fetch(entry):
        raise RuntimeError("nope")

    reg = AgentRegistry(Registry(path=path, agents={}), fetch_card=fetch)
    with pytest.raises(AgentUnreachableError):
        await reg.add("planner", "http://localhost:9001", None, persist=True)

    assert not path.exists()
    assert reg.names() == []


async def test_add_without_persist_is_in_memory_only(tmp_path):
    path = tmp_path / "agents.json"

    async def fetch(entry):
        return make_card(entry.name)

    reg = AgentRegistry(Registry(path=path, agents={}), fetch_card=fetch)
    await reg.add("planner", "http://localhost:9001", None, persist=False)

    assert reg.names() == ["planner"]
    assert not path.exists()


async def test_add_does_not_register_in_memory_when_persist_fails(tmp_path):
    # Create a regular file where the parent directory should be
    afile = tmp_path / "afile"
    afile.touch()

    # Point the path nested under the file, so mkdir will fail
    path = afile / "agents.json"

    async def fetch(entry):
        return make_card(entry.name)

    reg = AgentRegistry(Registry(path=path, agents={}), fetch_card=fetch)

    # Verify that save_agent would actually fail with this path
    with pytest.raises(OSError):
        from mcp_a2a_bridge.config import save_agent
        save_agent(path, AgentEntry(name="test", url="http://test", headers={}))

    # Now test that add() raises AND doesn't mutate in-memory state
    with pytest.raises(OSError):
        await reg.add("planner", "http://localhost:9001", None, persist=True)

    assert reg.names() == []


def test_summary_includes_instructions_text(tmp_path):
    from mcp_a2a_bridge.registry import ResolvedAgent, resolved_agent_summary
    f = tmp_path / "AGENTS.md"
    f.write_text("be nice")
    ok = resolved_agent_summary(ResolvedAgent(AgentEntry("a", "http://x", {}, str(f)), None, "down"))
    assert ok["instructions"]["text"] == "be nice"
    bad = resolved_agent_summary(ResolvedAgent(AgentEntry("a", "http://x", {}, str(tmp_path / "nope")), None, "down"))
    assert "error" in bad["instructions"]


def test_disabled_agent_is_not_fetched_or_usable(tmp_path):
    import asyncio, json
    from mcp_a2a_bridge.config import load_registry, set_enabled
    from mcp_a2a_bridge.registry import AgentDisabledError, AgentRegistry

    path = tmp_path / "agents.json"
    path.write_text(json.dumps({"agents": {"a": {"url": "http://x:1"}}}))
    calls = []

    async def fetch(entry):
        calls.append(entry.name)
        raise RuntimeError("down")

    reg = AgentRegistry(load_registry(path), fetch_card=fetch)
    set_enabled(path, "a", False)
    with pytest.raises(AgentDisabledError):
        reg.entry("a")
    summary = asyncio.run(reg.resolve_all())
    assert calls == []
    assert reg._summaries["a"]["enabled"] is False and "error" not in reg._summaries["a"]
    set_enabled(path, "a", True)
    assert reg.entry("a").enabled is True
