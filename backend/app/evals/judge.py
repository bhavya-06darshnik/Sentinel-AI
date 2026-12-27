"""Custom DeepEvalBaseLLM wrapping our hybrid LangChain chat model (Ollama / OpenAI-compatible / BYOK)."""

from __future__ import annotations

import json
from typing import Any

from deepeval.models.base_model import DeepEvalBaseLLM

from app.llm.factory import get_chat_model, get_model_name
from app.llm.structured import extract_json_object, strip_thinking_tags


def _to_text(content: Any) -> str:
    return strip_thinking_tags(content if isinstance(content, str) else str(content))


class LocalJudgeLLM(DeepEvalBaseLLM):
    """Runs DeepEval LLM-as-a-judge using zero-cost Ollama, OpenAI-compatible, or BYOK models."""

    def __init__(self, model_name: str | None = None, temperature: float = 0.0) -> None:
        self._model_name = model_name or get_model_name("judge")
        self._temperature = temperature
        self._client: Any = None
        super().__init__(model=self._model_name)

    def load_model(self) -> Any:
        if self._client is None:
            self._client = get_chat_model(role="judge", temperature=self._temperature)
        return self._client

    def generate(self, prompt: str, schema: Any = None) -> Any:
        model = self.load_model()
        if schema is not None:
            schema_prompt = (
                f"{prompt}\n\nRespond ONLY with a valid JSON object matching this schema:\n"
                f"{json.dumps(schema.model_json_schema())}"
            )
            for method in ("json_mode", None):
                try:
                    structured = (
                        model.with_structured_output(schema, method=method)
                        if method
                        else model.with_structured_output(schema)
                    )
                    result = structured.invoke(schema_prompt)
                    if result is not None:
                        return result
                except Exception:
                    pass
            resp = model.invoke(
                f"{prompt}\n\nRespond ONLY with a single valid JSON object. No markdown fences or prose."
            )
            txt = _to_text(resp.content)
            try:
                return schema.model_validate_json(extract_json_object(txt))
            except Exception:
                return extract_json_object(txt) if "{" in txt else txt

        resp = model.invoke(prompt)
        return _to_text(resp.content)

    async def a_generate(self, prompt: str, schema: Any = None) -> Any:
        model = self.load_model()
        if schema is not None:
            schema_prompt = (
                f"{prompt}\n\nRespond ONLY with a valid JSON object matching this schema:\n"
                f"{json.dumps(schema.model_json_schema())}"
            )
            for method in ("json_mode", None):
                try:
                    structured = (
                        model.with_structured_output(schema, method=method)
                        if method
                        else model.with_structured_output(schema)
                    )
                    result = await structured.ainvoke(schema_prompt)
                    if result is not None:
                        return result
                except Exception:
                    pass
            resp = await model.ainvoke(
                f"{prompt}\n\nRespond ONLY with a single valid JSON object. No markdown fences or prose."
            )
            txt = _to_text(resp.content)
            try:
                return schema.model_validate_json(extract_json_object(txt))
            except Exception:
                return extract_json_object(txt) if "{" in txt else txt

        resp = await model.ainvoke(prompt)
        return _to_text(resp.content)

    def get_model_name(self) -> str:
        return self._model_name
