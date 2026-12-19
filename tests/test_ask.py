import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from retrieval import config as retrieval_config
from retrieval.pipeline import build_index
from retrieval.articles import ARTICLES


@pytest.fixture
def ask_app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://fake")
    monkeypatch.setenv("MINI_TRIAGE_API_KEY", "ask-test-key")
    retrieval_config.INDEX_PATH = str(tmp_path / "index.json")

    # Build a real index (mock Ollama embed)
    with patch("retrieval.embedding.embed_texts", return_value=[[0.5] * 384] * 9):
        build_index(ARTICLES)

    from app.main import app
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