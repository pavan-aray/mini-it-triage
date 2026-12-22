from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from llm.pipeline import ask
import requests


@pytest.fixture(autouse=True)
def judge_mode(monkeypatch):
    monkeypatch.setenv("TRIAGE_ANSWER_MODE", "judge")


@pytest.fixture
def ask_app(monkeypatch):
    monkeypatch.setenv("MINI_TRIAGE_API_KEY", "ask-test-key")
    return app


def test_ask_returns_cited_answer(ask_app):
    """A VPN question should return steps with citations that match chunk text."""
    fake_answer = {
        "status": "answered",
        "steps": [
            "Disable sleep on power adapter [1]",
            "Set wireless adapter to Maximum Performance [1]",
        ],
        "citations": [
            {
                "source_id": "vpn-guide",
                "chunk_index": 0,
                "excerpt": "the OS is killing the tunnel to save power",
            }
        ],
    }

    fake_chunks = [
        {
            "source_id": "vpn-guide",
            "chunk_index": 0,
            "text": "If your VPN connection drops after the laptop sleeps, the OS is killing the tunnel to save power.",
            "embedding": [0.5] * 384,
            "score": 0.92,
        },
        {
            "source_id": "account-setup",
            "chunk_index": 0,
            "text": "If you see 'Access Denied' at the SSO portal, confirm your email domain.",
            "embedding": [0.1] * 384,
            "score": 0.3,
        },
    ]

    with patch("llm.pipeline.retrieve", return_value=fake_chunks):
        with patch("llm.pipeline.chat", return_value=fake_answer):
            with TestClient(ask_app) as client:
                resp = client.post(
                    "/v1/ask",
                    json={"question": "My VPN drops after sleep"},
                    headers={"X-API-Key": "ask-test-key"},
                )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "answered"
    assert len(body["steps"]) == 2
    assert body["citations"][0]["source_id"] == "vpn-guide"


def test_ask_rejects_fabricated_citation(ask_app):
    """If the model quotes text that isn't in the chunk, reject it."""
    bad_answer = {
        "status": "answered",
        "steps": ["Do the thing [1]"],
        "citations": [
            {
                "source_id": "vpn-guide",
                "chunk_index": 0,
                "excerpt": "this text was never in the article",
            }
        ],
    }

    fake_chunks = [
        {
            "source_id": "vpn-guide",
            "chunk_index": 0,
            "text": "If your VPN connection drops after the laptop sleeps, the OS is killing the tunnel to save power.",
            "embedding": [0.5] * 384,
            "score": 0.92,
        },
    ]

    with patch("llm.pipeline.retrieve", return_value=fake_chunks):
        with patch("llm.pipeline.chat", return_value=bad_answer):
            with TestClient(ask_app) as client:
                resp = client.post(
                    "/v1/ask",
                    json={"question": "My VPN drops"},
                    headers={"X-API-Key": "ask-test-key"},
                )

    assert resp.status_code == 200
    assert resp.json()["status"] == "insufficient_evidence"


CHUNK = {
    "source_id": "account-setup",
    "chunk_index": 2,
    "text": "Use the link which sends a 15-minute token to your registered email.",
    "score": 0.8,
}
QUOTE = {
    "source_id": "account-setup",
    "chunk_index": 2,
    "excerpt": "sends a 15-minute token to your registered email",
}


@pytest.mark.parametrize("chunks", [[], [{**CHUNK, "score": 0.54}]])
def test_empty_or_weak_skips_chat(chunks):
    with (
        patch("llm.pipeline.retrieve", return_value=chunks),
        patch("llm.pipeline.chat") as chat,
    ):
        assert ask("reset")["status"] == "insufficient_evidence"
        chat.assert_not_called()


@pytest.mark.parametrize(
    "citations",
    [
        None,
        [],
        [{}],
        [None],
        [{**QUOTE, "excerpt": ""}],
        [{**QUOTE, "excerpt": " "}],
        [{**QUOTE, "chunk_index": 1}],
        [{**QUOTE, "source_id": "printer-setup"}],
        [{**QUOTE, "excerpt": QUOTE["excerpt"].replace("15", "90")}],
        [QUOTE, {**QUOTE, "excerpt": "SENDS"}],
    ],
)
def test_invalid_citation_abstains(citations):
    answer = {"status": "answered", "steps": ["Reset [1]"]}
    if citations is not None:
        answer["citations"] = citations
    with (
        patch("llm.pipeline.retrieve", return_value=[CHUNK]),
        patch("llm.pipeline.chat", return_value=answer),
    ):
        assert ask("reset")["status"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "answer",
    [
        None,
        [],
        {},
        {"status": "insufficient_evidence"},
        {"status": "answered", "steps": ["Reset [2]"], "citations": [QUOTE]},
    ],
)
def test_invalid_or_abstaining_answer(answer):
    with (
        patch("llm.pipeline.retrieve", return_value=[CHUNK]),
        patch("llm.pipeline.chat", return_value=answer),
    ):
        assert ask("reset")["status"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "stage", ["retrieval.pipeline.embed_query", "llm.pipeline.chat"]
)
def test_ollama_unavailable(ask_app, stage):
    with (
        patch(
            "retrieval.pipeline.load_index", return_value=[{**CHUNK, "embedding": [1]}]
        ),
        patch("retrieval.pipeline.index_exists", return_value=True),
        patch("retrieval.pipeline.embed_query", return_value=[1]),
        patch(stage, side_effect=requests.Timeout("private information")),
        TestClient(ask_app) as client,
    ):
        response = client.post(
            "/v1/ask", json={"question": "reset"}, headers={"X-API-Key": "ask-test-key"}
        )
    assert response.status_code == 503
    assert "private information" not in response.text
