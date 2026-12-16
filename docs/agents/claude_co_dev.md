# claude_co_dev — Claude Code co-developer

A2A agent on `127.0.0.1:9016` (`examples/run_claude_co_developer.py`, launchd `com.chanwit.claude-co-dev`). Wraps `claude -p` and returns its final answer.

## Runtime

| Setting | Value |
|---|---|
| Model / effort | `claude-sonnet-5-5` (latest Sonnet), effort `medium` |
| Working dir | the `mcp-a2a-bridge` repo (override with `CLAUDE_CO_DEV_CWD`); also the only `--add-dir` |
| Tools | `Read,Edit,Write,Grep,Glob,Bash` |
| Permissions | `--permission-mode acceptEdits`; no `--dangerously-skip-permissions` |
| Limits | 15-minute timeout, heartbeat every 15 s, no memory between tasks (`--no-session-persistence`) |

System prompt: implement the change, keep the diff small, run relevant tests, report what changed and the test result; do not commit, push, or touch files outside the repository.

## Good tasks

- Fix a bug, add a test, small refactor, explain code, in the repo above. Give file paths and the expected outcome.

## Cautions

- `Bash` is allowed so it can run tests, and it is not sandboxed. Keep tasks narrow and review the diff.
- To work in another repo, set `CLAUDE_CO_DEV_CWD` in the launchd plist and reload the job.
