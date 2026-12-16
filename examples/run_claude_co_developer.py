"""Claude Code co-developer (latest Sonnet) as an A2A agent on port 9016."""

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

PORT = 9016
# Scoped to one repo by default; override with CLAUDE_CO_DEV_CWD.
DEFAULT_WORKSPACE = Path(
    os.environ.get("CLAUDE_CO_DEV_CWD", Path(__file__).resolve().parent.parent)
).expanduser()
MODEL = "claude-sonnet-5-5"
EFFORT = "medium"
TOOLS = "Read,Edit,Write,Grep,Glob,Bash"
TIMEOUT_SECONDS = 900
HEARTBEAT_SECONDS = 15
CODEV_INSTRUCTIONS = (
    "You are a co-developer. Implement the requested change in the working repository, "
    "keep the diff small, run the relevant tests, and reply with what changed and the "
    "test result. Do not commit, push, or touch files outside the repository."
)
_claude_path = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
CLAUDE_BIN = str(Path(_claude_path).expanduser().resolve())


def _process_reply(stdout: bytes, stderr: bytes, returncode: int) -> str:
    """Return useful diagnostics from a Claude subprocess."""
    output = stdout.decode(errors="replace").strip()
    diagnostics = stderr.decode(errors="replace").strip()
    if returncode == 0:
        return output or diagnostics or "Claude returned no response."
    detail = diagnostics or output or "Claude exited without an error message."
    return f"Claude exited with status {returncode}: {detail}"


def build_command(prompt: str) -> list[str]:
    return [
        CLAUDE_BIN,
        "--tools", TOOLS,
        "--append-system-prompt", CODEV_INSTRUCTIONS,
        "-p", prompt,
        "--add-dir", str(DEFAULT_WORKSPACE),
        "--allowedTools", TOOLS,
        "--permission-mode", "acceptEdits",  # no --dangerously-skip-permissions
        "--model", MODEL,
        "--effort", EFFORT,
        "--no-session-persistence",
    ]


def build_card(port: int = PORT) -> AgentCard:
    return AgentCard(
        name="claude_co_dev",
        description="Claude Code (Sonnet) acting as a local coding co-developer",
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
                id="coding",
                name="Coding",
                description="Analyze, modify, and test code in the working repository",
                tags=["code", "development", "testing"],
                examples=["fix this bug", "add a unit test"],
            )
        ],
    )


class ClaudeCoDevExecutor(AgentExecutor):
    def __init__(self, activity_writer: ActivityWriter | None = None) -> None:
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._cancelled: set[str] = set()
        self._activity_writer = (
            activity_writer if activity_writer is not None else build_activity_writer("claude_co_dev")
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

        if (refusal := disabled_reason("claude_co_dev")) is not None:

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
            deadline = loop.time() + TIMEOUT_SECONDS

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
                            [Part(text="Claude co-dev exceeded the 15-minute timeout.")]
                        )
                    )
                    self._record_activity(task.id, source, "failed", "Claude co-dev exceeded the timeout.")
                    return
                try:
                    await asyncio.wait_for(
                        asyncio.shield(communicate_task),
                        timeout=min(HEARTBEAT_SECONDS, remaining),
                    )
                except TimeoutError:
                    await updater.start_work(
                        updater.new_agent_message([Part(text="Claude co-dev is still working.")])
                    )
                    self._record_activity(task.id, source, "working", "Claude co-dev is still working.")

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
                updater.new_agent_message([Part(text=f"Claude co-dev failed: {exc}")])
            )
            self._record_activity(task.id, source, "failed", f"Claude co-dev failed: {exc}")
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
            await updater.cancel(updater.new_agent_message([Part(text="Claude co-dev canceled.")]))
            source = self._activity_writer.source_for(context) if self._activity_writer else "remote"
            self._record_activity(task.id, source, "canceled", "Claude co-dev canceled.")


def build_app(card: AgentCard) -> FastAPI:
    handler = DefaultRequestHandler(
        agent_executor=ClaudeCoDevExecutor(),
        task_store=SQLiteTaskStore(Path.home() / ".hermes" / "a2a" / "claude-co-dev.sqlite3"),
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
