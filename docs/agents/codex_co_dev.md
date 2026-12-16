# codex_co_dev — Codex CLI co-developer

A2A agent on `127.0.0.1:9012` (`examples/run_codex_co_developer.py`). Wraps `codex exec` and returns its final answer.

## Runtime

| Setting | Value |
|---|---|
| Command | `codex exec --sandbox workspace-write --color never -C <bridge repo> <prompt>` |
| Working dir | the `mcp-a2a-bridge` repo root (`-C`) |
| Sandbox | `workspace-write`: can edit files in the repo, no unrestricted shell/network |
| Timeout | 10 minutes, heartbeat every 15 s |
| Model | Codex CLI default (not set by the bridge) |
| Prompt | sent as-is; the bridge adds no system prompt |

## Instructions Codex actually reads

Codex loads `AGENTS.md` from its `-C` directory, so the repo's `AGENTS.md` (project map, setup, contribution workflow) applies to every task. Keep it current; this file only documents the agent.

## Good tasks

- Implement or fix something in this repo, add a unit test, explain a module.
- Include file paths and the expected outcome in the message; it has no memory of earlier tasks unless you reuse the A2A `task_id`.

## Not suited for

- Work outside the bridge repo (it cannot change `-C` per task). Use `copilot_main_dev` (`cwd:` prefix) or `agy_co_dev` instead.
- Commits, pushes, or network calls (blocked by the sandbox).
