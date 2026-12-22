"""Expose Antigravity CLI as a local A2A co-developer."""

from __future__ import annotations

import asyncio
import os
import shlex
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


_AGY_SEARCH_DIRS = (
    Path.home() / ".local" / "bin",
    Path("/opt/homebrew/bin"),
    Path("/usr/local/bin"),
)


def _resolve_agy_bin() -> str | None:
    """Find an absolute Antigravity CLI path, or return None when unavailable."""
    found = shutil.which("agy")
    if found:
        return str(Path(found).resolve())

    for directory in _AGY_SEARCH_DIRS:
        candidate = directory / "agy"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)

    return None


AGY_BIN = _resolve_agy_bin()
AGY_MODEL = "gemini-helium-high"
AGY_TIMEOUT_SECONDS = 600
HEARTBEAT_SECONDS = 15
REPO_ROOT = Path(__file__).resolve().parent.parent
# Tasks may start with "cwd: /path"; it must be inside one of these roots.
ALLOWED_ROOTS = [
    Path(root).expanduser().resolve()
    for root in os.environ.get("AGY_ALLOWED_ROOTS", str(Path.home() / "WorkSpace")).split(os.pathsep)
    if root
]


def split_cwd(prompt: str, default: Path) -> tuple[Path, str, str | None]:
    """Return (cwd, prompt without the cwd line, error) for an optional first-line "cwd: <path>"."""
    first, _, rest = prompt.partition("\n")
    if not first.strip().lower().startswith("cwd:"):
        return default, prompt, None
    cwd = Path(first.split(":", 1)[1].strip()).expanduser().resolve()
    if not any(cwd == root or root in cwd.parents for root in ALLOWED_ROOTS):
        allowed = ", ".join(str(root) for root in ALLOWED_ROOTS)
        return default, prompt, f"cwd {cwd} is outside the allowed roots: {allowed}"
    if not cwd.is_dir():
        return default, prompt, f"cwd {cwd} is not a directory"
    return cwd, rest.lstrip(), None


def build_command(prompt: str) -> list[str]:
    """Build the Agy CLI command with the model pinned for this A2A agent."""
    if AGY_BIN is None:
        raise RuntimeError("Antigravity CLI is unavailable")
    return [
        AGY_BIN,
        "--output-format",
        "text",
        "--mode",
        "auto",
        "--model",
        AGY_MODEL,
        "--dangerously-skip-permissions",
        "-p",
        prompt,
    ]


def build_card(port: int) -> AgentCard:
    return AgentCard(
        name="agy_co_dev",
        description="Antigravity CLI acting as a local coding co-developer",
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
                description="Analyze, modify, and test code. Prefix with 'cwd: /path/to/repo' (must be under the allowed roots) to choose the repository.",
                tags=["code", "development", "testing"],
                examples=["fix this bug", "cwd: /Users/me/WorkSpace/project\nadd a unit test"],
            )
        ],
    )


class AgyExecutor(AgentExecutor):
    def __init__(self, activity_writer: ActivityWriter | None = None) -> None:
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._cancelled: set[str] = set()
        self._activity_writer = (
            activity_writer if activity_writer is not None else build_activity_writer("agy_co_dev")
        )

    def _record_activity(self, task_id: str, source: str, state: str, text: str) -> None:
        if self._activity_writer is None:
            return
        try:
            self._activity_writer.record(task_id, source=source, state=state, text=text)
        except Exception:
            pass

    async def _stop_process(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except TimeoutError:
            process.kill()
            await process.wait()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)

        if (refusal := disabled_reason("agy_co_dev")) is not None:

            await updater.failed(updater.new_agent_message([Part(text=refusal)]))

            return
        await updater.start_work()
        source = self._activity_writer.source_for(context) if self._activity_writer else "remote"
        self._record_activity(task.id, source, "working", "Task received.")
        if AGY_BIN is None:
            message = "Antigravity CLI is unavailable. Install it and restart agy_co_dev."
            await updater.failed(updater.new_agent_message([Part(text=message)]))
            self._record_activity(task.id, source, "failed", message)
            return

        cwd, prompt, cwd_error = split_cwd(get_message_text(context.message), REPO_ROOT)
        if cwd_error:
            await updater.failed(updater.new_agent_message([Part(text=cwd_error)]))
            self._record_activity(task.id, source, "failed", cwd_error)
            return
        child_env = os.environ.copy()
        child_env["PATH"] = os.pathsep.join(
            [str(directory) for directory in _AGY_SEARCH_DIRS] + [child_env.get("PATH", "")]
        )
        command = build_command(prompt)
        process = None
        communicate_task = None
        try:
            process = await asyncio.create_subprocess_exec(
                "/bin/zsh",
                "-dfc",
                f'source "$HOME/.zshrc" >/dev/null 2>&1; exec {shlex.join(command)}',
                cwd=str(cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=child_env,
            )
            self._processes[task.id] = process
            communicate_task = asyncio.create_task(process.communicate())
            loop = asyncio.get_running_loop()
            deadline = loop.time() + AGY_TIMEOUT_SECONDS

            while not communicate_task.done():
                remaining = deadline - loop.time()
                if remaining <= 0:
                    await self._stop_process(process)
                    communicate_task.cancel()
                    try:
                        await communicate_task
                    except asyncio.CancelledError:
                        pass
                    await updater.failed(
                        updater.new_agent_message(
                            [Part(text="Antigravity execution exceeded the 10-minute timeout.")]
                        )
                    )
                    self._record_activity(
                        task.id, source, "failed", "Antigravity execution exceeded the timeout."
                    )
                    return
                try:
                    await asyncio.wait_for(
                        asyncio.shield(communicate_task),
                        timeout=min(HEARTBEAT_SECONDS, remaining),
                    )
                except TimeoutError:
                    await updater.start_work(
                        updater.new_agent_message([Part(text="Antigravity is still working.")])
                    )
                    self._record_activity(task.id, source, "working", "Antigravity is still working.")

            stdout, stderr = await communicate_task
            if task.id in self._cancelled:
                return
            reply = stdout.decode().strip() if process.returncode == 0 else stderr.decode().strip()
            event = updater.new_agent_message([Part(text=reply or "Antigravity returned no response.")])
            if process.returncode == 0:
                await updater.complete(event)
                self._record_activity(
                    task.id, source, "completed", reply or "Antigravity returned no response."
                )
            else:
                await updater.failed(event)
                self._record_activity(
                    task.id, source, "failed", reply or "Antigravity returned no response."
                )
        except asyncio.CancelledError:
            if process is not None:
                await self._stop_process(process)
            raise
        except Exception as exc:
            await updater.failed(
                updater.new_agent_message([Part(text=f"Antigravity execution failed: {exc}")])
            )
            self._record_activity(task.id, source, "failed", f"Antigravity execution failed: {exc}")
        finally:
            self._processes.pop(task.id, None)
            self._cancelled.discard(task.id)

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id or (context.current_task.id if context.current_task else None)
        if task_id is None:
            return
        self._cancelled.add(task_id)
        process = self._processes.get(task_id)
        if process is not None:
            await self._stop_process(process)
        task = context.current_task
        if task is not None:
            updater = TaskUpdater(event_queue, task.id, task.context_id)
            await updater.cancel(
                updater.new_agent_message([Part(text="Antigravity execution canceled.")])
            )
            source = self._activity_writer.source_for(context) if self._activity_writer else "remote"
            self._record_activity(task.id, source, "canceled", "Antigravity execution canceled.")


def build_app(card: AgentCard) -> FastAPI:
    handler = DefaultRequestHandler(
        agent_executor=AgyExecutor(),
        task_store=SQLiteTaskStore(
            Path.home() / ".hermes" / "a2a" / "agy_co_dev.sqlite3"
        ),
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9014
    uvicorn.run(build_app(build_card(port)), host="127.0.0.1", port=port, log_level="info")
