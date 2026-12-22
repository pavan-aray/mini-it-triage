import json
from unittest.mock import patch

import pytest

from llm.pipeline import answer_from_chunks
from llm.verify import verify_citations
from retrieval.articles import ARTICLES
from retrieval.chunking import chunk_text

CHUNKS = [
    {
        "source_id": "printer-setup",
        "chunk_index": 1,
        "score": 0.85,
        "text": chunk_text(ARTICLES["printer-setup"]["text"])[1],
    },
    {
        "source_id": "account-setup",
        "chunk_index": 2,
        "score": 0.71,
        "text": chunk_text(ARTICLES["account-setup"]["text"])[2],
    },
]


def select(content):
    trace = {}
    with patch(
        "llm.ollama.post", return_value={"message": {"content": content}}
    ) as post:
        result = answer_from_chunks(
            "How long is the reset token valid?", CHUNKS, 0.55, trace
        )
    return result, trace, post.call_args.args[1]


def test_sentence_id_resolves_to_actual_rank_chunk_and_quote():
    result, trace, payload = select('{"ids":[3]}')
    assert trace["decision"] == "verified"
    assert payload["format"]["properties"]["ids"]["items"]["enum"] == [1, 2, 3]
    assert payload["options"]["num_predict"] == 48
    options = json.loads(payload["messages"][1]["content"])["sentences"]
    assert options[2]["text"] == CHUNKS[1]["text"]
    assert result["steps"] == [CHUNKS[1]["text"] + " [2]"]
    assert result["citations"] == [
        {"source_id": "account-setup", "chunk_index": 2, "excerpt": CHUNKS[1]["text"]}
    ]
    assert "15-minute" in result["steps"][0]
    assert verify_citations(result, CHUNKS)


def test_multiple_sentences_from_same_chunk():
    result, _, _ = select('{"ids":[1,2]}')
    assert len(result["citations"]) == 2
    assert all(s.endswith("[1]") for s in result["steps"])
    assert verify_citations(result, CHUNKS)


@pytest.mark.parametrize(
    ("content", "decision"),
    [
        ('{"ids":[]}', "model_abstained"),
        ('{"ids":[0]}', "invalid_selection"),
        ('{"ids":[-1]}', "invalid_selection"),
        ('{"ids":[1,4]}', "invalid_selection"),
        ('{"ids":[3,3]}', "invalid_selection"),
        ('{"ids":[true]}', "invalid_selection"),
        ('{"ids":["3"]}', "invalid_selection"),
        ('{"ids":[3],"excerpt":"90-minute token"}', "malformed_output"),
        ('{"ids":', "malformed_output"),
        ("null", "malformed_output"),
    ],
)
def test_refusal_and_invalid_outputs_are_distinguishable(content, decision):
    result, trace, _ = select(content)
    assert result["status"] == "insufficient_evidence"
    assert trace["decision"] == decision
    assert not trace["citations_verified"]
    assert "90-minute" not in str(result)
