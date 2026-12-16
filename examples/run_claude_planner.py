"""Claude Code planner (Opus 5.5, 1M context, high effort) as an A2A agent on port 9015."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path

import uvicorn
from a2a.helpers import get_message_text, new_task_from_user_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Part
from fastapi import FastAPI
from mcp_a2a_bridge.agent_gate import disabled_reason
from mcp_a2a_bridge.activity_writer import ActivityWriter, build_activity_writer
from mcp_a2a_bridge.sqlite_task_store import SQLiteTaskStore

PORT = 9015
DEFAULT_WORKSPACE = Path.home() / "WorkSpace"
MODEL = "claude-opus-5-5[1m]"  # [1m] = 1M-token context window
EFFORT = "high"
PLAN_TIMEOUT_SECONDS = 1800
HEARTBEAT_SECONDS = 15
PLANNER_INSTRUCTIONS = (
    "You are a software planner. Investigate the request with the read-only tools, "
    "then return a concrete implementation plan: goal, assumptions, ordered steps with "
    "the files involved, risks, and how to verify. Do not modify files or run commands."
)
_claude_path = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
CLAUDE_BIN = str(Path(_claude_path).expanduser().resolve())


def _process_reply(stdout: bytes, stderr: bytes, returncode: int) -> str:
    """Return useful diagnostics from a Claude subprocess."""
    output = stdout.decode(errors="replace").strip()
    diagnostics = stderr.decode(errors="replace").strip()
    if returncode == 0:
        return output or diagnostics or "Claude returned no plan text."
    detail = diagnostics or output or "Claude exited without an error message."
    return f"Claude exited with status {returncode}: {detail}"


def build_command(prompt: str) -> list[str]:
    return [
        CLAUDE_BIN,
        "--tools", "Read,Grep,Glob",  # read-only: a planner must not edit or run anything
        "--append-system-prompt", PLANNER_INSTRUCTIONS,
        "-p", prompt,
        "--add-dir", str(DEFAULT_WORKSPACE),
        "--allowedTools", "Read,Grep,Glob",
        "--model", MODEL,
        "--effort", EFFORT,
        "--no-session-persistence",
    ]


def build_card(port: int = PORT) -> AgentCard:
    return AgentCard(
        name="claude_planner",
        description="Claude Opus 5.5 (1M context, high effort) acting as a read-only planner",
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                protocol_version="1.0",
                url=f"http://127.0.0.1:{port}/",
            )
        ],
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(streaming=True),
        skills=[
            AgentSkill(
                id="planning",
                name="Planning",
                description="Produce implementation plans, architecture breakdowns, and task decompositions",
                tags=["plan", "architecture", "design"],
                examples=["plan how to add X to this repo", "break this feature into steps"],
            )
        ],
    )


class ClaudePlannerExecutor(AgentExecutor):
    def __init__(self, activity_writer: ActivityWriter | None = None) -> None:
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._cancelled: set[str] = set()
        self._activity_writer = (
            activity_writer if activity_writer is not None else build_activity_writer("claude_planner")
        )

    def _record_activity(self, task_id: str, source: str, state: str, text: str) -> None:
        if self._activity_writer is None:
            return
        try:
            self._activity_writer.record(task_id, source=source, state=state, text=text)
        except Exception:
            pass

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)

        if (refusal := disabled_reason("claude_planner")) is not None:

            await updater.failed(updater.new_agent_message([Part(text=refusal)]))

            return
        await updater.start_work()
        source = self._activity_writer.source_for(context) if self._activity_writer else "remote"
        self._record_activity(task.id, source, "working", "Task received.")

        child_env = os.environ.copy()
        child_env["PATH"] = os.pathsep.join(
            [str(Path.home() / ".local" / "bin"), child_env.get("PATH", "")]
        )
        child_env.setdefault("TERM", "xterm-256color")
        child_env["CI"] = "1"
        child_env["NO_COLOR"] = "1"
        child_env["CLAUDE_CODE_NO_FLICKER"] = "1"

        process = None
        communicate_task = None
        try:
            process = await asyncio.create_subprocess_exec(
                *build_command(get_message_text(context.message)),
                cwd=DEFAULT_WORKSPACE,
                env=child_env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._processes[task.id] = process
            communicate_task = asyncio.create_task(process.communicate())
            loop = asyncio.get_running_loop()
            deadline = loop.time() + PLAN_TIMEOUT_SECONDS

            # Heartbeats keep the A2A stream alive; clients can time out and poll tasks/get.
            while not communicate_task.done():
                remaining = deadline - loop.time()
                if remaining <= 0:
                    process.kill()
                    await process.wait()
                    communicate_task.cancel()
                    try:
                        await communicate_task
                    except asyncio.CancelledError:
                        pass
                    await updater.failed(
                        updater.new_agent_message(
                            [Part(text="Claude planning exceeded the 30-minute timeout.")]
                        )
                    )
                    self._record_activity(task.id, source, "failed", "Claude planning exceeded the timeout.")
                    return
                try:
                    await asyncio.wait_for(
                        asyncio.shield(communicate_task),
                        timeout=min(HEARTBEAT_SECONDS, remaining),
                    )
                except TimeoutError:
                    await updater.start_work(
                        updater.new_agent_message([Part(text="Claude planning is still in progress.")])
                    )
                    self._record_activity(task.id, source, "working", "Claude planning is still in progress.")

            stdout, stderr = await communicate_task
            if task.id in self._cancelled:
                return
            assert process.returncode is not None
            reply = _process_reply(stdout, stderr, process.returncode)
            event = updater.new_agent_message([Part(text=reply)])
            if process.returncode == 0:
                await updater.complete(event)
                self._record_activity(task.id, source, "completed", reply)
            else:
                await updater.failed(event)
                self._record_activity(task.id, source, "failed", reply)
        except asyncio.CancelledError:
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()
            raise
        except Exception as exc:
            await updater.failed(
                updater.new_agent_message([Part(text=f"Claude planner failed: {exc}")])
            )
            self._record_activity(task.id, source, "failed", f"Claude planner failed: {exc}")
        finally:
            self._processes.pop(task.id, None)
            self._cancelled.discard(task.id)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id or (context.current_task.id if context.current_task else None)
        if task_id is None:
            return
        self._cancelled.add(task_id)
        process = self._processes.get(task_id)
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except TimeoutError:
                process.kill()
                await process.wait()
        task = context.current_task
        if task is not None:
            updater = TaskUpdater(event_queue, task.id, task.context_id)
            await updater.cancel(updater.new_agent_message([Part(text="Claude planning canceled.")]))
            source = self._activity_writer.source_for(context) if self._activity_writer else "remote"
            self._record_activity(task.id, source, "canceled", "Claude planning canceled.")


def build_app(card: AgentCard) -> FastAPI:
    handler = DefaultRequestHandler(
        agent_executor=ClaudePlannerExecutor(),
        task_store=SQLiteTaskStore(Path.home() / ".hermes" / "a2a" / "claude-planner.sqlite3"),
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    uvicorn.run(build_app(build_card(port)), host="127.0.0.1", port=port, log_level="info")
