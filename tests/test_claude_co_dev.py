from examples.run_claude_co_developer import build_card, build_command


def test_co_dev_uses_latest_sonnet_and_no_permission_bypass():
    cmd = build_command("fix x")
    assert cmd[cmd.index("--model") + 1] == "claude-sonnet-5-5"
    assert cmd[cmd.index("--permission-mode") + 1] == "acceptEdits"
    assert "--dangerously-skip-permissions" not in cmd


def test_card_name_and_port():
    card = build_card(9016)
    assert card.name == "claude_co_dev"
    assert card.supported_interfaces[0].url == "http://127.0.0.1:9016/"
