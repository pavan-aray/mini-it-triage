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


def test_live_preflight_preserves_reports_on_outage(tmp_path, monkeypatch):
    from evaluation.evaluate import main

    path = tmp_path / "live.json"
    monkeypatch.setattr("sys.argv", ["evaluate", "--live", "--output", str(path)])
    with (
        patch("evaluation.evaluate.models_ready", return_value=False),
        pytest.raises(SystemExit) as stop,
    ):
        main()
    assert stop.value.code == 2
    assert not path.exists()


def test_live_run_and_review_without_regenerating(tmp_path, monkeypatch):
    from evaluation import evaluate
    from retrieval import config

    path = tmp_path / "live.json"
    root = tmp_path / "evaluation"
    root.mkdir()
    for name in ["dataset.json", "calibration.json"]:
        (root / name).write_bytes((ROOT / name).read_bytes())
    monkeypatch.setattr(evaluate, "ROOT", root)
    monkeypatch.setattr(config, "INDEX_PATH", "unused")
    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "judge")
    argv = ["evaluate", "--live", "--output", str(path)]
    monkeypatch.setattr("sys.argv", argv + ["--no-review"])
    chunks = [
        {
            "source_id": "account-setup",
            "chunk_index": 2,
            "score": 0.8,
            "text": "15-minute token",
        }
    ]
    answer = {
        "status": "answered",
        "steps": ["15-minute token [1]"],
        "citations": [
            {
                "source_id": "account-setup",
                "chunk_index": 2,
                "excerpt": "15-minute token",
            }
        ],
    }
    with (
        patch("evaluation.evaluate.models_ready", return_value=True),
        patch(
            "retrieval.pipeline.embed_texts",
            side_effect=lambda texts: [[1] for _ in texts],
        ),
        patch("evaluation.evaluate.retrieve", return_value=chunks) as retriever,
        patch(
            "llm.pipeline.chat",
            side_effect=[answer] + [{"status": "insufficient_evidence"}] * 19,
        ) as chat,
    ):
        evaluate.main()
        report = json.loads(path.read_text())
        assert report["metrics"]["answer_correctness"] is None
        assert len(report["calibration_sweep"]) == 5
        assert report["cases"][0]["decision"] == "verified"
        monkeypatch.setattr("sys.argv", argv + ["--review"])
        with patch("builtins.input", side_effect=["y", "15 minutes"]):
            evaluate.main()
        assert (
            retriever.call_count == 28 and chat.call_count == 17
        )  # three explicit overrides
        assert json.loads(path.read_text())["metrics"]["answer_correctness"] == 1
        monkeypatch.setattr("sys.argv", argv)
        with pytest.raises(SystemExit):
            evaluate.main()
        assert (
            json.loads(path.read_text())["cases"][0]["review"]["notes"] == "15 minutes"
        )


def test_smoke_runs_five_cases_without_calibration(tmp_path, monkeypatch):
    from evaluation import evaluate

    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "judge")
    output = tmp_path / "sample.json"
    monkeypatch.setattr(
        "sys.argv",
        ["evaluate", "--live", "--smoke", "--no-review", "--output", str(output)],
    )
    chunk = {
        "source_id": "account-setup",
        "chunk_index": 2,
        "text": "The token lasts 15 minutes.",
        "score": 0.71,
    }
    with (
        patch("evaluation.evaluate.prepare_live"),
        patch("evaluation.evaluate.retrieve", return_value=[chunk]) as retrieve,
        patch(
            "llm.ollama.post",
            return_value={"message": {"content": '{"supported":true}'}},
        ),
    ):
        evaluate.main()
    report = json.loads(output.read_text())
    assert report["suite"] == "smoke"
    assert report["calibration_sweep"] == report["calibration"] == []
    assert [q["id"] for q in report["cases"]] == ["D1", "D2", "P3", "U4", "I1"]
    assert retrieve.call_count == 5
    # Always approving the passage still fails U4. The explicit override is blocked separately.
    assert report["metrics"]["citation_validity"] == 1
    assert report["metrics"]["correct_abstention_rate"] == 0.5
    assert report["metrics"]["answer_correctness"] is None


def test_original_live_results_recompute():
    report = json.loads((ROOT / "runs" / "ollama-2026-12-22.json").read_text())
    assert metrics(report["cases"]) == report["metrics"]
    assert sweep(report["calibration"]) == report["calibration_sweep"]
    supported = [c for c in report["cases"] if c["target"]]
    assert len(supported) == 12
    assert all(c["top3"][0]["chunk"] == c["target"] for c in supported)
    assert Counter(c["decision"] for c in supported) == {
        "invalid_evidence": 11,
        "model_abstained": 1,
    }


def test_review_marks_required_abstentions_without_a_prompt(tmp_path):
    from evaluation.evaluate import review

    original = json.loads((ROOT / "runs" / "smoke-2026-12-22.json").read_text())
    assert metrics(original["cases"]) == original["metrics"]
    for row in original["cases"]:
        row["review"] = None
    with patch(
        "builtins.input", side_effect=["n", "VPN", "n", "Clock", "n", "IAM"]
    ) as prompts:
        review(original, tmp_path / "review.json")
    assert prompts.call_count == 6
    assert original["metrics"]["answer_correctness"] == 0
    assert original["metrics"]["supported_success"] == 0
    assert original["metrics"]["citation_validity"] == 1
    assert original["metrics"]["correct_abstention_rate"] == 0
    assert original["cases"][-1]["review"]["reviewer"] == "rubric"
