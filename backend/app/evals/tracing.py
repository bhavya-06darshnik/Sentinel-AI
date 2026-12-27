"""Local LangChain callback handler capturing agent/LLM/tool trajectory spans into SQLite."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler

from app.db import repository as repo
from app.db.models import utc_now_iso


class LocalTrajectoryHandler(AsyncCallbackHandler):
    """Records LangGraph/LangChain run spans locally without any paid cloud tracer."""

    def __init__(self, investigation_id: str) -> None:
        self.investigation_id = investigation_id
        self._active: dict[str, dict[str, Any]] = {}
        self._buffer: list[dict[str, Any]] = []

    def _start(self, run_id: UUID, name: str, span_type: str, input_data: dict[str, Any]) -> None:
        self._active[str(run_id)] = {
            "span_name": name,
            "span_type": span_type,
            "input": input_data,
            "t0": time.monotonic(),
            "started_at": utc_now_iso(),
        }

    def _finish(self, run_id: UUID, output_data: dict[str, Any]) -> None:
        entry = self._active.pop(str(run_id), None)
        if not entry:
            return
        latency_ms = int((time.monotonic() - entry["t0"]) * 1000)
        self._buffer.append(
            {
                "span_name": entry["span_name"],
                "span_type": entry["span_type"],
                "input": entry["input"],
                "output": output_data,
                "latency_ms": latency_ms,
                "started_at": entry["started_at"],
            }
        )

    async def on_chat_model_start(
        self, serialized: dict[str, Any], messages: list[list[Any]], *, run_id: UUID, **kwargs: Any
    ) -> None:
        name = serialized.get("name") or serialized.get("id", ["chat_model"])[-1]
        preview = ""
        if messages and messages[0]:
            preview = str(getattr(messages[0][-1], "content", ""))[:400]
        self._start(run_id, str(name), "llm", {"prompt_preview": preview})

    async def on_llm_end(self, response: Any, *, run_id: UUID, **kwargs: Any) -> None:
        preview = ""
        try:
            gen = response.generations[0][0]
            preview = str(getattr(gen, "text", ""))[:400]
        except Exception:
            pass
        self._finish(run_id, {"response_preview": preview})

    async def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, {"error": str(error)[:400]})

    async def on_tool_start(
        self, serialized: dict[str, Any], input_str: str, *, run_id: UUID, **kwargs: Any
    ) -> None:
        self._start(run_id, serialized.get("name", "tool"), "tool", {"input": input_str[:400]})

    async def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, {"output": str(output)[:400]})

    async def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._finish(run_id, {"error": str(error)[:400]})

    async def on_chain_start(
        self, serialized: dict[str, Any], inputs: dict[str, Any], *, run_id: UUID, **kwargs: Any
    ) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "chain"
        if name in {"intake_planner", "human_review", "evidence_gatherer", "evidence_normalizer", "investigator_analyst", "followup_planner", "report_synthesizer", "citation_auditor"}:
            self._start(run_id, name, "node", {"keys": list(inputs.keys()) if isinstance(inputs, dict) else []})

    async def on_chain_end(self, outputs: dict[str, Any], *, run_id: UUID, **kwargs: Any) -> None:
        if str(run_id) in self._active:
            out_keys = list(outputs.keys()) if isinstance(outputs, dict) else []
            self._finish(run_id, {"output_keys": out_keys})

    async def flush(self) -> None:
        for span in self._buffer:
            try:
                await repo.record_span(
                    self.investigation_id,
                    span["span_name"],
                    span["span_type"],
                    span["input"],
                    span["output"],
                    span["latency_ms"],
                    span["started_at"],
                )
            except Exception:
                pass
        self._buffer.clear()
