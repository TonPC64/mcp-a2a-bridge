---
name: llm-council
description: Expose and register a local LLM Council server as an A2A agent.
version: 0.1.0
author: TonPC64, Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [A2A, Council, Review, Architecture]
    related_skills: [setup, contribute]
---

# LLM Council A2A Skill

Use this workflow when running `examples/run_llm_council_agent.py` to expose a local LLM Council instance as a read-only A2A agent (`llm_council`) for design comparison, debugging, code review, and test planning.

## Prerequisites

- `mcp-a2a-bridge` installed (`uv pip install -e ".[dashboard]"` or `uv pip install -e .` with `fastapi`, `uvicorn`, `httpx`, and `a2a-sdk[http-server]`)
- A running local LLM Council backend (default `http://127.0.0.1:8001`)

## Procedure

1. Start the LLM Council A2A adapter on loopback:
   ```bash
   A2A_BRIDGE_DASHBOARD=1 uv run python3 examples/run_llm_council_agent.py
   ```
   Optional environment variables:
   - `LLM_COUNCIL_A2A_PORT`: A2A server port (default `9013`)
   - `LLM_COUNCIL_URL`: upstream LLM Council base URL (default `http://127.0.0.1:8001`)
   - `LLM_COUNCIL_TIMEOUT`: request timeout in seconds (default `300`)
2. Register the agent with the MCP bridge (using `a2a_add_agent` or your local registry):
   - Name: `llm_council`
   - URL: `http://127.0.0.1:9013`
3. Call `llm_council` via `a2a_send_message` for non-editing multi-model synthesis (architecture, debugging, diff review, test planning).

## Verification

- `curl -s http://127.0.0.1:9013/.well-known/agent-card.json` returns the `llm_council` agent card.
- `a2a_list_agents` shows `llm_council` with `reachable: true`.

## Pitfalls

- `llm_council` does not edit repository files; use a coding agent (`codex_co_dev`, `agy_co_dev`, or `copilot_main_dev`) to apply changes.
- Keep `LLM_COUNCIL_URL` and `LLM_COUNCIL_A2A_PORT` bound to loopback unless protected by network controls.
- Do not commit local `.a2a-agents.json` or `~/.config/a2a-bridge/agents.json` files.
