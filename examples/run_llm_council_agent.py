"""Expose the local LLM Council as an A2A brainstorming/review agent."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import uvicorn
from a2a.helpers import get_message_text, new_task_from_user_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import add_a2a_routes_to_fastapi, create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Part
from fastapi import FastAPI

from mcp_a2a_bridge.agent_gate import disabled_reason
from mcp_a2a_bridge.activity_writer import build_activity_writer
from mcp_a2a_bridge.sqlite_task_store import SQLiteTaskStore

PORT = int(os.environ.get("LLM_COUNCIL_A2A_PORT", "9013"))
COUNCIL_URL = os.environ.get("LLM_COUNCIL_URL", "http://127.0.0.1:8001").rstrip("/")
TIMEOUT = float(os.environ.get("LLM_COUNCIL_TIMEOUT", "300"))


def build_card(port: int) -> AgentCard:
    return AgentCard(
        name="llm_council",
        description="Independent multi-model council for software design, debugging, code review, and test planning",
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", protocol_version="1.0", url=f"http://127.0.0.1:{port}/")
        ],
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[
            AgentSkill(
                id="software-council",
                name="Software Council",
                description="Get independent model opinions and a synthesized recommendation without editing files",
                tags=["brainstorm", "architecture", "debugging", "code-review", "testing"],
                examples=["compare designs for this API", "review this diff", "analyze this bug"],
            )
        ],
    )


class CouncilExecutor(AgentExecutor):
    def __init__(self) -> None:
        self._activity = build_activity_writer("llm_council")

    def _record(self, task_id: str, state: str, text: str) -> None:
        if self._activity is not None:
            self._activity.record(task_id, source="a2a", state=state, text=text)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)

        if (refusal := disabled_reason("llm_council")) is not None:

            await updater.failed(updater.new_agent_message([Part(text=refusal)]))

            return
        await updater.start_work()
        prompt = get_message_text(context.message)
        self._record(task.id, "working", "Council started.")

        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                created = await client.post(f"{COUNCIL_URL}/api/conversations", json={})
                created.raise_for_status()
                conversation_id = created.json()["id"]
                response = await client.post(
                    f"{COUNCIL_URL}/api/conversations/{conversation_id}/message",
                    json={"content": prompt},
                )
                response.raise_for_status()
                payload = response.json()

            final = payload.get("stage3", {}).get("response")
            if not final or str(final).startswith("Error:"):
                raise RuntimeError(f"Council synthesis failed: {final}")

            message = updater.new_agent_message([Part(text=str(final))])
            await updater.complete(message)
            self._record(task.id, "completed", str(final))
        except Exception as exc:
            detail = f"LLM Council failed: {exc}"
            await updater.failed(updater.new_agent_message([Part(text=detail)]))
            self._record(task.id, "failed", detail)
    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id or (context.current_task.id if context.current_task else None)
        if task_id is not None:
            updater = TaskUpdater(event_queue, task_id, context.context_id)
            await updater.cancel(updater.new_agent_message([Part(text="Council task canceled.")]))


def build_app(card: AgentCard) -> FastAPI:
    handler = DefaultRequestHandler(
        agent_executor=CouncilExecutor(),
        task_store=SQLiteTaskStore(Path.home() / ".hermes" / "a2a" / "llm_council.sqlite3"),
        agent_card=card,
    )
    app = FastAPI()
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
    )
    return app


if __name__ == "__main__":
    uvicorn.run(build_app(build_card(PORT)), host="127.0.0.1", port=PORT, log_level="info")
