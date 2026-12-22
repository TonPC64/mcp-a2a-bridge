---
name: a2a-delegate
description: Discover connected A2A agents and delegate tasks through the a2a-mcp-bridge MCP server.
version: 0.1.0
author: TonPC64
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [A2A, MCP, Delegation, Agents]
    related_skills: [setup, llm-council]
---

# A2A Delegate Skill

Use this workflow whenever you need to send a task to another agent connected via the `a2a-mcp-bridge` MCP server (for planning, implementation, code review, or multi-model synthesis).

## MCP Tools

- `a2a_list_agents(refresh=false)` — List configured A2A agents, reachability, `enabled` status, descriptions, and skills. Set `refresh=true` to re-fetch cached agent cards.
- `a2a_send_message(agent, message, task_id?, context_id?, timeout_s=60, provider?)` — Send a prompt to an agent or continue an existing task.
- `a2a_get_task(agent, task_id)` — Poll an in-progress task after `a2a_send_message` returns `done: false`.
- `a2a_cancel_task(agent, task_id)` — Cancel a running task that is no longer needed.
- `a2a_add_agent(name, url, headers?, persist=true)` — Register a new A2A agent by base URL (verifies its agent card first).

## Procedure

1. **Discover available agents.**
   - Call `a2a_list_agents` before delegating so you know which agents exist, their skills, and whether they are `enabled: true` and `reachable: true`.
   - Pick the agent whose advertised skills match the task (for example, a reviewer or council agent for read-only review/design, or a co-developer agent for repository edits).
   - If a needed agent is `enabled: false`, inform the user (it must be re-enabled on the dashboard or in the agent registry before use).

2. **Write a self-contained task prompt.**
   - State the concrete goal, relevant file paths/symbols, constraints, and expected output (read-only analysis vs. code edits + tests).
   - If the target coding agent supports workspace routing (check its skill examples), put `cwd: /absolute/path/to/repo` on the first line when targeting a repository other than its default.
   - If targeting an agent that supports provider selection (such as the local Copilot A2A agent), optionally pass `provider: "litellm-auto"` or `provider: "github"`.

3. **Dispatch the task.**
   - Call `a2a_send_message` with the chosen `agent`, `message`, and an appropriate `timeout_s` (use `120`–`300` for coding or thorough review tasks).

4. **Handle the response state.**
   - `completed` (`done: true`): Read the reply and verify the work.
   - `working` or `submitted` (`done: false` with a `task_id`): Poll `a2a_get_task(agent, task_id)` until `done: true` (wait briefly between polls instead of tight-looping). Call `a2a_cancel_task(agent, task_id)` if the task is no longer needed.
   - `input_required`: Answer the agent's follow-up question by calling `a2a_send_message` again with the **same `task_id`** (and `context_id` if returned).
   - `failed`, `rejected`, or `canceled`: Surface the error clearly; retry with refined scope or fall back to another suitable reachable agent.

5. **Verify delegated work locally.**
   - Never assume a remote coding agent's edits are ready without checking. Inspect `git status` / `git diff` and run relevant tests locally before reporting completion.

## Pitfalls

- **No overlapping file edits:** Do not send two writing agents to edit the same files concurrently. Split work across independent files/branches, or run read-only reviewers alongside one writer.
- **Keep secrets out of prompts:** Never include tokens, API keys, passwords, or private credentials in `a2a_send_message` prompts or `a2a_add_agent` calls unless strictly required in auth headers.
- **Avoid tight polling loops:** When `done: false`, space out `a2a_get_task` calls so you do not flood the bridge or dashboard activity log.
- **Check reachability first:** If an agent returns unreachable after a restart, call `a2a_list_agents(refresh=true)` to refresh its cached card.
