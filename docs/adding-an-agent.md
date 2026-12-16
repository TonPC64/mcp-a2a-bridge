# Adding a new agent

An agent is any A2A server. The bridge only needs its URL; the dashboard reads the same registry file.

## 1. Run an A2A server

Copy the closest example in `examples/` and change the name, port, command, and card:

| Want | Start from |
|---|---|
| Claude Code that edits and tests code | `run_claude_co_developer.py` |
| Claude Code, read-only (plan or review) | `run_claude_planner.py`, `run_claude_reviewer.py` |
| Codex / Antigravity CLI | `run_codex_co_developer.py`, `run_agy_co_developer.py` |

Pick an unused port (taken: 9010 copilot, 9011 reviewer, 9012 codex, 9013 council, 9014 agy, 9015 planner, 9016 claude co-dev, 9100 dashboard). Check it works:

```bash
.venv/bin/python3 examples/run_my_agent.py 9017
curl http://127.0.0.1:9017/.well-known/agent-card.json
```

Notes when wrapping `claude -p`: do not pass `--bare` (it skips your login and fails with "Not logged in"); prefer `--permission-mode acceptEdits` plus `--allowedTools` over `--dangerously-skip-permissions`; set `--model` and `--effort` explicitly.

## 2. Keep it running (macOS launchd)

Copy `scripts/com.claude-co-dev.plist`, change the label, script, and log path, then:

```bash
cp scripts/com.my-agent.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.my-agent.plist
```

Set `A2A_BRIDGE_DASHBOARD=1` (and `A2A_BRIDGE_DASHBOARD_PORT=9100`) in the plist so its tasks show on the dashboard. After editing a plist run `launchctl bootout` then `bootstrap`; `kickstart -k` reuses the old plist. Use `python3`, not `python`.

## 3. Register it

Either call the MCP tool (saves to the registry file):

```
a2a_add_agent name=my_agent url=http://127.0.0.1:9017
```

or edit `~/.config/a2a-bridge/agents.json` (the dashboard reloads it live):

```json
{
  "agents": {
    "my_agent": {
      "url": "http://127.0.0.1:9017",
      "headers": {},
      "instructions_file": "/abs/path/to/docs/agents/my_agent.md",
      "enabled": true
    }
  }
}
```

| Key | Meaning |
|---|---|
| `url` | Required. Base URL of the A2A server. |
| `headers` | Optional auth headers sent to the agent. Treat as secrets. |
| `instructions_file` | Optional. A prompt or AGENTS.md shown in the dashboard's agent details. |
| `enabled` | Optional, default `true`. `false` = never contacted by the bridge, and the example agents refuse tasks too (see `agent_gate.py`; call `disabled_reason(name)` at the top of `execute`). Toggle it on the dashboard. |

## 4. Document it

Add `docs/agents/<name>.md` (runtime settings, tools, limits, good tasks, cautions) and point `instructions_file` at it.

## 5. Verify

- `a2a_list_agents` shows it `reachable: true`.
- It appears on the dashboard at `http://127.0.0.1:9100` with its toggle.
- Send a tiny read-only task, e.g. "Reply with exactly one word: ready".
- After a reboot it should come back on its own (`RunAtLoad` and `KeepAlive` in the plist).
