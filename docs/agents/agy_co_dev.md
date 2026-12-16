# agy_co_dev — Antigravity CLI co-developer

A2A agent on `127.0.0.1:9014` (`examples/run_agy_co_developer.py`, started by launchd job `com.chanwit.agy-co-dev`; plist in `scripts/com.agy-co-dev.plist`). Wraps `agy -p` and returns its text output.

## Runtime

| Setting | Value |
|---|---|
| Command | `agy --output-format text --mode auto --dangerously-skip-permissions -p <prompt>` |
| Working dir | the `mcp-a2a-bridge` repo by default; a task can start with `cwd: /path` to use another folder under `AGY_ALLOWED_ROOTS` (default `~/WorkSpace`) |
| Permissions | auto mode with all tool permissions auto-approved. **No sandbox**: it can edit any file under its working dir and run commands |
| Timeout | 10 minutes, heartbeat every 15 s |
| Model | Antigravity CLI default (not set by the bridge) |
| Prompt | sent as-is; the bridge adds no system prompt |
| Shell | runs via `zsh -dfc` after sourcing `~/.zshrc` |

## Good tasks

- Multi-file edits, refactors, test writing, repo investigation across projects under `~/WorkSpace`.
- Put the target repo path in the message (e.g. `Repo: /Users/chanwit/WorkSpace/AI/mcp-a2a-bridge`), since the working dir is the whole workspace.

## Cautions

- Because permissions are auto-approved and unsandboxed, give narrow, explicit tasks and review the resulting diff.
- Do not ask it to commit, push, or touch credentials unless intended.
