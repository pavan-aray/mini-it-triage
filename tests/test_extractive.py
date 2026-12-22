import json
from unittest.mock import patch

import pytest

from evaluation import evaluate
from evaluation.replay import REVIEWED, SOURCE, passages, replay
from llm.config import MIN_LEAD, STRONG_SCORE, required_models
from llm.evidence import confident_match
from llm.pipeline import answer_from_chunks


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        ([], False),
        ([0.54, 0.1], False),
        ([0.63], False),
        ([0.65], True),
        ([0.65, 0.63], True),
        ([0.61, 0.55], False),
        ([0.64, 0.5], True),
        ([0.56, 0.559], False),
    ],
)
def test_policy(scores, expected):
    assert confident_match([{"score": s} for s in scores], 0.55) is expected


def test_calibration_values():
    rows = json.loads(evaluate.read(SOURCE))["calibration"]
    best = max(evaluate.sweep(rows), key=lambda point: point["correct"])
    assert best["threshold"] == STRONG_SCORE
    worst_negative_lead = max(
        row["top3"][0]["score"] - row["top3"][1]["score"]
        for row in rows
        if not row["target"]
    )
    assert MIN_LEAD - 0.01 <= worst_negative_lead < MIN_LEAD
    assert all(
        confident_match(row["top3"], 0.55) == bool(row["target"]) for row in rows
    )


def test_saved_replay_is_reproducible_without_network():
    report = json.loads(evaluate.read(REVIEWED))
    with patch("llm.pipeline.chat", side_effect=AssertionError("unexpected chat")):
        result = replay(json.loads(evaluate.read(SOURCE)))
    assert result["passages_sha256"] == report["passages_sha256"]
    evaluate.reuse_reviews(result, report)
    assert result["metrics"] == report["metrics"]
    assert result["metrics"]["average_latency_ms"] is None
    assert result["metrics"]["supported_success"] == 0.9167
    assert result["metrics"]["correct_abstention_rate"] == 1
    assert [
        row["id"] for row in result["cases"] if row["target"] and "review" not in row
    ] == ["P6"]


def test_default_mode_skips_judge_and_respects_verification(monkeypatch):
    monkeypatch.delenv("TRIAGE_ANSWER_MODE", raising=False)
    assert required_models("embed") == ["embed"]
    chunks = [
        {"source_id": "demo", "chunk_index": 0, "score": 0.8, "text": "Demo text"}
    ]
    with patch("llm.pipeline.chat", side_effect=AssertionError("unexpected chat")):
        assert answer_from_chunks("question", chunks, 0.55)["status"] == "answered"
        with patch("llm.pipeline.verify_citations", return_value=False):
            assert (
                answer_from_chunks("question", chunks, 0.55)["status"]
                == "insufficient_evidence"
            )
    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "judge")
    assert required_models("embed") == ["embed", "llama3.2"]


def test_live_noninteractive_reuses_only_exact_matches(tmp_path, monkeypatch):
    output = tmp_path / "fresh.json"
    source = json.loads(evaluate.read(SOURCE))
    saved = {r["question"]: r for r in source["calibration"] + source["cases"]}
    lookup = passages()

    def retrieve(query, top_k):
        return [
            {**lookup[h["chunk"]], "score": h["score"]}
            for h in saved[query]["top3"][:top_k]
        ]

    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "extractive")
    monkeypatch.setattr(
        "sys.argv", ["evaluate", "--live", "--reuse-reviews", "--output", str(output)]
    )
    with (
        patch("evaluation.evaluate.prepare_live"),
        patch("evaluation.evaluate.retrieve", side_effect=retrieve),
        patch("builtins.input", side_effect=AssertionError("unexpected prompt")),
    ):
        evaluate.main()
    result = json.loads(output.read_text())
    assert result["models"] == ["nomic-embed-text"]
    assert result["calibrated_gate_correct"] == 8
    assert result["metrics"]["reviewed"] == 11
    assert result["cases"][0]["review"]["reviewer"] == "assistant"
    assert result["cases"][0]["review"]["reused_from"] == "extractive-replay.json"
    changed = result["cases"][0]
    changed["review"] = None
    changed["response"]["steps"] = ["Wrong answer [1]"]
    evaluate.reuse_reviews(result, json.loads(evaluate.read(REVIEWED)))
    assert changed["review"] is None
    assert result["metrics"]["answer_correctness"] is None
