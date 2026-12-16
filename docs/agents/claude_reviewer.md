# claude_reviewer — Claude Code code reviewer

A2A agent on `127.0.0.1:9011` (`examples/run_claude_reviewer.py`, launchd `com.chanwit.claude-reviewer`). Wraps `claude -p` and returns the review text.

## Runtime

| Setting | Value |
|---|---|
| Model / effort | `claude-opus-5-5[1m]` (1M context), effort `high` |
| Working dir | `/Users/chanwit/WorkSpace` (`--add-dir` the same) |
| Tools | `Read` only when a PR was preflighted, otherwise `Read,Bash`; permissions skipped (`--dangerously-skip-permissions`) |
| Limits | `--max-turns 12`, 15-minute timeout, heartbeat every 15 s |
| Session | `--no-session-persistence`: no memory between tasks (no `--bare`, which would skip the login) |
| Prompt | `You are a code reviewer. <your message>` plus the review budget below |

## PR preflight

If the message contains a PR URL (`https://<host>/<owner>/<repo>/pull/<n>`), the bridge first runs `gh pr view` and `gh pr diff` (using `Repository: <path>` from the message as the working dir, else `~/WorkSpace`) and passes Claude the metadata, the repo's root `AGENTS.md` (first 20k chars) and the diff (first 120k chars). Claude then reviews that context without re-fetching. If `gh` fails or the repo path is missing, it falls back to a plain prompt.

## Review budget (appended system prompt)

Inspect the PR metadata, the diff, and only directly affected files and tests. No broad repository searches, no unrelated docs, no full test suite. At most eight tool turns; return the review as soon as the diff is understood.

## Good tasks

- `Review this PR: <url>` with `Repository: /path/to/repo` on its own line.
- Review a pasted diff or a specific file for bugs, style, and risk.

## Cautions

- Large diffs are truncated; the reviewer only sees the supplied portion.
- Tools are not sandboxed, so keep it to review work and don't ask it to edit files.
