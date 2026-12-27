"""Background async runner managing LangGraph execution, SSE fan-out, cancellation, and resume."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.config import get_settings
from app.db import repository as repo
from app.evals.tracing import LocalTrajectoryHandler
from app.graph.workflow import build_investigation_graph
from app.llm.factory import BYOKOverride, reset_byok_override, set_byok_override


class InvestigationRunner:
    """Singleton coordinator for running investigations with live SSE streaming."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)
        # Bound concurrent runs so free-tier API deployments queue smoothly instead of tripping 429s.
        self._semaphore = asyncio.Semaphore(2)

    def subscribe(self, inv_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[inv_id].append(q)
        return q

    def unsubscribe(self, inv_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(inv_id)
        if subs and q in subs:
            subs.remove(q)

    async def emit(
        self,
        inv_id: str,
        node: str,
        event_type: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        event = await repo.append_trace_event(inv_id, node, event_type, message, payload)
        for q in list(self._subscribers.get(inv_id, [])):
            await q.put(event)

    def is_running(self, inv_id: str) -> bool:
        task = self._tasks.get(inv_id)
        return task is not None and not task.done()

    def start(
        self,
        inv_id: str,
        initial_state: dict[str, Any],
        byok: BYOKOverride | None = None,
        session_id: str | None = None,
    ) -> None:
        task = asyncio.create_task(self._run(inv_id, initial_state, byok=byok, session_id=session_id))
        self._tasks[inv_id] = task

    def resume(
        self,
        inv_id: str,
        edited_plan: dict[str, Any],
        byok: BYOKOverride | None = None,
        session_id: str | None = None,
    ) -> None:
        task = asyncio.create_task(self._run(inv_id, Command(resume=edited_plan), byok=byok, session_id=session_id))
        self._tasks[inv_id] = task

    async def cancel(self, inv_id: str) -> bool:
        task = self._tasks.get(inv_id)
        if task and not task.done():
            task.cancel()
            await repo.update_investigation(inv_id, status="cancelled")
            await self.emit(inv_id, "workflow", "status", "Investigation cancelled by user.", {"status": "cancelled"})
            return True
        return False

    async def _run(
        self,
        inv_id: str,
        graph_input: Any,
        byok: BYOKOverride | None = None,
        session_id: str | None = None,
    ) -> None:
        token = set_byok_override(byok) if byok is not None else None
        settings = get_settings()
        cp_path = settings.checkpoint_db_path
        cp_path.parent.mkdir(parents=True, exist_ok=True)
        local_handler = LocalTrajectoryHandler(inv_id)
        callbacks: list[Any] = [local_handler]

        # Also attach DeepEval's LangChain CallbackHandler when importable cleanly
        try:
            from deepeval.integrations.langchain import CallbackHandler as DeepEvalCallbackHandler

            callbacks.append(DeepEvalCallbackHandler())
        except Exception:
            pass

        thread_id = f"{session_id}:{inv_id}" if session_id else inv_id
        config = {
            "configurable": {"thread_id": thread_id},
            "callbacks": callbacks,
        }
        try:
            async with self._semaphore:
                await repo.update_investigation(inv_id, status="running")
                async with AsyncSqliteSaver.from_conn_string(str(cp_path)) as checkpointer:
                    graph = build_investigation_graph(self.emit, checkpointer=checkpointer)
                    await graph.ainvoke(graph_input, config=config)

                # Check whether execution stopped at HITL interrupt or completed
                detail = await repo.get_investigation_detail(inv_id)
                if detail and detail["status"] == "completed" and detail.get("config", {}).get("auto_eval"):
                    await self.emit(inv_id, "deepeval", "node_start", "Running automatic DeepEval assessment…", {})
                    try:
                        from app.evals.runner import run_deepeval_for_investigation

                        eval_res = await run_deepeval_for_investigation(inv_id)
                        await self.emit(
                            inv_id,
                            "deepeval",
                            "node_end",
                            f"DeepEval finished (overall score: {eval_res.get('overall_score')}).",
                            {"eval_run_id": eval_res.get("id"), "overall_score": eval_res.get("overall_score")},
                        )
                    except Exception as exc:
                        await self.emit(inv_id, "deepeval", "warning", f"Auto-eval failed: {exc}", {})
        except asyncio.CancelledError:
            await repo.update_investigation(inv_id, status="cancelled")
            raise
        except Exception as exc:
            await repo.update_investigation(inv_id, status="failed", error=str(exc))
            await self.emit(
                inv_id,
                "workflow",
                "error",
                f"Investigation failed: {exc}",
                {"status": "failed", "error": str(exc)},
            )
        finally:
            await local_handler.flush()
            if token is not None:
                reset_byok_override(token)


runner = InvestigationRunner()
