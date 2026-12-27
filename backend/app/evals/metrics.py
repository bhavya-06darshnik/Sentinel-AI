"""DeepEval metric definitions tailored for traceable multi-source investigations."""

from __future__ import annotations

from typing import Any

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
    GEval,
)

try:
    from deepeval.test_case import SingleTurnParams as _EvalParam
except ImportError:
    from deepeval.test_case import LLMTestCaseParams as _EvalParam  # type: ignore[no-redef]


def build_investigation_metrics(judge_model: Any) -> list[Any]:
    """Construct standard + custom GEval metrics evaluated by the local open-source judge."""
    return [
        FaithfulnessMetric(
            threshold=0.7,
            model=judge_model,
            include_reason=True,
            async_mode=False,
        ),
        AnswerRelevancyMetric(
            threshold=0.7,
            model=judge_model,
            include_reason=True,
            async_mode=False,
        ),
        ContextualRelevancyMetric(
            threshold=0.6,
            model=judge_model,
            include_reason=True,
            async_mode=False,
        ),
        GEval(
            name="Citation Traceability",
            criteria=(
                "Evaluate whether factual claims in the actual output are properly supported by inline "
                "evidence citations formatted like [E-001], [E-002], etc., without fabricating facts "
                "beyond the provided retrieval context."
            ),
            evaluation_params=[
                _EvalParam.INPUT,
                _EvalParam.ACTUAL_OUTPUT,
                _EvalParam.RETRIEVAL_CONTEXT,
            ],
            model=judge_model,
            threshold=0.7,
            async_mode=False,
        ),
        GEval(
            name="Contradiction Handling",
            criteria=(
                "Evaluate whether the report transparently surfaces uncertainties, conflicting evidence, "
                "and unresolved knowledge gaps rather than presenting contested claims with false certainty."
            ),
            evaluation_params=[
                _EvalParam.ACTUAL_OUTPUT,
                _EvalParam.RETRIEVAL_CONTEXT,
            ],
            model=judge_model,
            threshold=0.65,
            async_mode=False,
        ),
        GEval(
            name="Investigation Completeness",
            criteria=(
                "Evaluate whether the report systematically addresses all major facets of the complex "
                "input question and synthesizes a clear executive summary, findings, confidence matrix, "
                "and open questions."
            ),
            evaluation_params=[
                _EvalParam.INPUT,
                _EvalParam.ACTUAL_OUTPUT,
            ],
            model=judge_model,
            threshold=0.7,
            async_mode=False,
        ),
    ]
