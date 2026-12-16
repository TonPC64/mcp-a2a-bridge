from examples.run_claude_planner import build_card, build_command


def test_planner_uses_opus_1m_high_and_read_only_tools():
    cmd = build_command("plan x")
    assert cmd[cmd.index("--model") + 1] == "claude-opus-5-5[1m]"
    assert cmd[cmd.index("--effort") + 1] == "high"
    assert cmd[cmd.index("--tools") + 1] == "Read,Grep,Glob"
    assert "--dangerously-skip-permissions" not in cmd


def test_card_name_and_port():
    card = build_card(9015)
    assert card.name == "claude_planner"
    assert card.supported_interfaces[0].url == "http://127.0.0.1:9015/"
