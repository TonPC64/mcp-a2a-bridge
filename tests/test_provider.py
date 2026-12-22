"""Tests for optional provider field on AgentEntry and summaries."""

import json
from pathlib import Path

from mcp_a2a_bridge.config import AgentEntry, load_registry
from mcp_a2a_bridge.registry import ResolvedAgent, resolved_agent_summary


def test_load_registry_reads_optional_provider(tmp_path: Path):
    cfg = tmp_path / "agents.json"
    cfg.write_text(
        json.dumps(
            {
                "agents": {
                    "claude_reviewer": {"url": "http://127.0.0.1:9011", "provider": " Claude "},
                    "plain": {"url": "http://127.0.0.1:9012"},
                }
            }
        )
    )
    registry = load_registry(cfg)
    assert registry.agents["claude_reviewer"].provider == "Claude"
    assert registry.agents["plain"].provider is None


def test_resolved_agent_summary_includes_provider_when_set():
    with_provider = ResolvedAgent(
        entry=AgentEntry(name="a", url="http://127.0.0.1:9011", provider="Claude"),
        card=None,
        error=None,
    )
    without_provider = ResolvedAgent(
        entry=AgentEntry(name="b", url="http://127.0.0.1:9012"),
        card=None,
        error=None,
    )
    assert resolved_agent_summary(with_provider)["provider"] == "Claude"
    assert "provider" not in resolved_agent_summary(without_provider)
