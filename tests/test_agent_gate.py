import json

from mcp_a2a_bridge.agent_gate import disabled_reason


def test_disabled_reason(tmp_path, monkeypatch):
    cfg = tmp_path / "agents.json"
    monkeypatch.setenv("A2A_BRIDGE_CONFIG", str(cfg))
    cfg.write_text(json.dumps({"agents": {
        "on": {"url": "http://x:1"},
        "off": {"url": "http://x:2", "enabled": False},
    }}))
    assert disabled_reason("on") is None
    assert "disabled" in disabled_reason("off")
    assert disabled_reason("unknown") is None  # not registered: do not refuse
    cfg.write_text("{ not json")
    assert disabled_reason("off") is None  # broken config fails open
