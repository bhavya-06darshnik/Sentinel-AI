"""Opt-in DeepEval benchmark suite (run with: pytest -m eval)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from deepeval.test_case import LLMTestCase

from app.evals.judge import LocalJudgeLLM
from app.evals.metrics import build_investigation_metrics

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "app" / "evals" / "golden_dataset.json"


@pytest.mark.eval
def test_golden_dataset_structure():
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert len(cases) >= 5
    for c in cases:
        assert "question" in c and "must_cover" in c


@pytest.mark.eval
def test_deepeval_local_judge_smoke():
    judge = LocalJudgeLLM()
    metrics = build_investigation_metrics(judge)
    tc = LLMTestCase(
        input="Compare solar PV and offshore wind emissions.",
        actual_output=(
            "## Executive Summary\n"
            "Utility solar PV emits roughly 41 gCO2e/kWh [E-001], while offshore wind averages "
            "12 gCO2e/kWh [E-002]. Both require grid balancing due to intermittency, though estimates "
            "vary across regions and study boundaries [E-001][E-002]."
        ),
        retrieval_context=[
            "[E-001] Solar PV lifecycle GHG emissions average about 41 gCO2e/kWh; estimates vary by manufacturing grid mix.",
            "[E-002] Offshore wind lifecycle GHG emissions average around 12 gCO2e/kWh with capacity factors near 40-50%.",
        ],
    )
    faithfulness = metrics[0]
    faithfulness.measure(tc)
    assert faithfulness.score is not None
