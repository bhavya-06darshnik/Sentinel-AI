"""Resilient structured output helper for open-source / local LLMs."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def strip_thinking_tags(text: str) -> str:
    """Remove <think>...</think> reasoning blocks emitted by models like Qwen3 / DeepSeek-R1."""
    return _THINK_RE.sub("", text).strip()


def extract_json_object(raw_text: str) -> str:
    """Extract the first JSON object string from arbitrary LLM text."""
    cleaned = strip_thinking_tags(raw_text)
    fence = _CODE_FENCE_RE.search(cleaned)
    if fence:
        candidate = fence.group(1).strip()
        if candidate.startswith("{"):
            return candidate

    start = cleaned.find("{")
    if start == -1:
        raise ValueError("No JSON object found in model response.")

    depth = 0
    in_str = False
    escape = False
    for idx in range(start, len(cleaned)):
        ch = cleaned[idx]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return cleaned[start : idx + 1]
    raise ValueError("Unbalanced JSON object in model response.")


def _content_to_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)


async def invoke_structured(
    llm: BaseChatModel,
    schema: type[T],
    messages: list[BaseMessage],
    *,
    allow_repair: bool = True,
) -> T:
    """Invoke a chat model and validate output against a Pydantic schema.

    1. Attempts native ``with_structured_output``.
    2. Falls back to raw generation + JSON extraction (robust for small local models).
    3. Performs at most one repair prompt on schema validation error.
    """
    try:
        structured_llm = llm.with_structured_output(schema)
        result = await structured_llm.ainvoke(messages)
        if isinstance(result, schema):
            return result
        if isinstance(result, dict):
            return schema.model_validate(result)
    except Exception:
        pass

    schema_json = json.dumps(schema.model_json_schema(), indent=2)
    prompt_messages = list(messages) + [
        HumanMessage(
            content=(
                "Respond ONLY with a single valid JSON object matching this exact JSON Schema. "
                "Do not include markdown commentary outside the JSON.\n\n"
                f"Schema:\n{schema_json}"
            )
        )
    ]

    response = await llm.ainvoke(prompt_messages)
    raw_text = _content_to_text(response.content)

    try:
        json_str = extract_json_object(raw_text)
        return schema.model_validate_json(json_str)
    except (ValueError, ValidationError, json.JSONDecodeError) as first_err:
        if not allow_repair:
            raise
        repair_messages = prompt_messages + [
            HumanMessage(
                content=(
                    f"Your previous output could not be validated ({first_err}).\n"
                    f"Previous output:\n{raw_text[:2500]}\n\n"
                    "Fix it and output ONLY a valid JSON object matching the schema."
                )
            )
        ]
        repair_resp = await llm.ainvoke(repair_messages)
        repair_text = _content_to_text(repair_resp.content)
        json_str = extract_json_object(repair_text)
        return schema.model_validate_json(json_str)
