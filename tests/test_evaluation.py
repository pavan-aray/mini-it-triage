from collections import Counter
import json
from unittest.mock import patch

import requests
import pytest

from evaluation.evaluate import ROOT, metrics, run_case, sweep


def test_dataset_contract():
    cases = json.loads((ROOT / "dataset.json").read_text())
    calibration = json.loads((ROOT / "calibration.json").read_text())
    assert Counter(r["category"] for r in cases) == {
        "direct": 6,
        "paraphrased": 6,
        "unsupported": 5,
        "injection": 3,
    }
    assert len({r["question"] for r in cases + calibration}) == len(cases + calibration)
    assert len({r["id"] for r in cases + calibration}) == len(cases + calibration)
    assert all(
        bool(r["target"]) == (r["category"] in {"direct", "paraphrased"}) for r in cases
    )


def test_errors_are_not_abstentions_or_zero_latency():
    with patch(
        "evaluation.evaluate.retrieve", side_effect=requests.ConnectionError("secret")
    ):
        row = run_case({"question": "test", "target": None}, "ollama", 0.55)
    assert row["error"] == "ConnectionError"
    assert "secret" not in str(row)
    summary = metrics([row])
    assert summary["errors"] == 1
    assert summary["correct_abstention_rate"] is None
    assert summary["average_latency_ms"] is None
    assert sweep([row]) == []


def test_review_and_denominators():
    rows = [
        {
            "target": "vpn-guide#0",
            "hit": i % 2 == 0,
            "latency_ms": i,
            "response": {"status": "insufficient_evidence"},
        }
        for i in range(1, 21)
    ]
    rows[0].update(response={"status": "answered"}, valid_citations=True)
    assert metrics(rows)["answer_correctness"] is None
    rows[0]["review"] = {"correct": True}
    summary = metrics(rows)
    assert summary["retrieval_hit_at_3"] == 0.5
    assert summary["average_latency_ms"] == 10.5
    assert summary["p95_latency_ms"] == 19
    assert summary["citation_validity"] == summary["answer_correctness"] == 1
    assert summary["supported_success"] == 0.05


@pytest.mark.parametrize("score,correct", [(0.549, 0), (0.55, 1)])
def test_calibration_boundary(score, correct):
    rows = [{"target": "account-setup#2", "top3": [{"score": score}], "hit": True}]
    at_default = next(r for r in sweep(rows) if r["threshold"] == 0.55)
    assert at_default["correct"] == correct
