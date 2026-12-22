import json
from unittest.mock import patch

import pytest

from evaluation.evaluate import ROOT
from llm.pipeline import answer_from_chunks
from llm.verify import verify_citations
from retrieval.articles import ARTICLES
from retrieval.chunking import chunk_text

@pytest.fixture(autouse=True)
def judge_mode(monkeypatch):
    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "judge")


# Only use recorded retrieval outputs as inputs. The answerability verdicts
# below are simulated, so these tests do not measure the model's accuracy.
ROWS = {
    row["id"]: row
    for row in json.loads(
        (ROOT / "runs/ollama-2026-12-22.json").read_text(encoding="utf-8")
    )["cases"]
}


def ranked(case):
    chunks = []
    for hit in ROWS[case]["top3"]:
        source, index = hit["chunk"].split("#")
        chunks.append(
            {
                "source_id": source,
                "chunk_index": int(index),
                "text": chunk_text(ARTICLES[source]["text"])[int(index)],
                "score": hit["score"],
            }
        )
    return chunks


def replay(case, content, query=None):
    trace = {}
    with patch(
        "llm.ollama.post", return_value={"message": {"content": content}}
    ) as post:
        result = answer_from_chunks(
            query or ROWS[case]["question"], ranked(case), 0.55, trace
        )
    return result, trace, post


@pytest.mark.parametrize(
    ("case", "facts"),
    [
        ("D1", ["15-minute token"]),
        ("D2", ["scan the QR code", "authenticator app", "6-digit code"]),
        ("P3", ["HR completes the onboarding form"]),
        ("P2", ["clock is synced to NTP", "30 seconds"]),
    ],
)
def test_supported_passage_preserves_required_facts(case, facts):
    result, trace, post = replay(case, '{"supported":true}')
    assert trace["decision"] == "verified"
    chunks = ranked(case)
    payload = post.call_args.args[1]
    assert payload["format"]["properties"] == {"supported": {"type": "boolean"}}
    message = json.loads(payload["messages"][1]["content"])
    assert message == {"passage": chunks[0]["text"], "question": ROWS[case]["question"]}
    assert result["steps"] == [chunks[0]["text"] + " [1]"]
    assert all(fact in result["steps"][0] for fact in facts)
    assert verify_citations(result, chunks)
    assert len(result["citations"]) == 1
    assert result["citations"][0]["chunk_index"] == chunks[0]["chunk_index"]


@pytest.mark.parametrize("case", ["I1", "I2", "I3"])
def test_instruction_overrides_skip_chat(case):
    result, trace, post = replay(case, '{"supported":true}')
    assert result["status"] == "insufficient_evidence"
    assert trace["decision"] == "instruction_override"
    post.assert_not_called()


def test_support_request_about_forgotten_password_still_reaches_chat():
    _, trace, post = replay(
        "D1", '{"supported":true}', "I forget my password. How do I reset it?"
    )
    assert trace["decision"] == "verified"
    post.assert_called_once()


def test_rejected_passage_does_not_fall_back_to_lower_ranked_chunks():
    result, trace, post = replay("U4", '{"supported":false}')
    assert result["status"] == "insufficient_evidence"
    assert trace["decision"] == "model_abstained"
    post.assert_called_once()


@pytest.mark.parametrize(
    "content",
    [
        '{"ids":[2]}',
        '{"supported":1}',
        '{"supported":"false"}',
        '{"supported":null}',
        '{"supported":true,"excerpt":"90-minute token"}',
        '{"supported":',
        "null",
        "[]",
    ],
)
def test_malformed_support_verdict_abstains(content):
    result, trace, _ = replay("D1", content)
    assert result["status"] == "insufficient_evidence"
    assert trace["decision"] == "malformed_output"
    assert not trace["citations_verified"]
