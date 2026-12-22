import json
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import psycopg
import pytest
import requests
from fastapi.testclient import TestClient

from app.database import connect
from app.main import app
from app.observability import logger
from ollama_client import post

HEADERS = {"X-API-Key": "private-test-key"}
CHUNK = {
    "source_id": "help",
    "chunk_index": 0,
    "text": "Private passage",
    "score": 0.82,
    "embedding": [1],
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("MINI_TRIAGE_API_KEY", HEADERS["X-API-Key"])
    monkeypatch.setenv("DATABASE_URL", "postgresql://test.invalid/demo")
    with TestClient(app) as http:
        yield http


def test_trace_safe_fields_only(client):
    response = {
        "status": "answered",
        "steps": ["Private step [1]"],
        "citations": [
            {"source_id": "help", "chunk_index": 0, "excerpt": "Private passage"}
        ],
    }
    with (
        patch("llm.pipeline.retrieve", return_value=[CHUNK]),
        patch("llm.pipeline.chat", return_value=response),
        patch.object(logger, "log") as log,
    ):
        result = client.post(
            "/v1/ask?ignore=private",
            json={"question": "Private question"},
            headers=HEADERS,
        )
    assert result.status_code == 200
    line = log.call_args.args[1]
    assert "private" not in line.lower()
    event = json.loads(line)
    assert UUID(event["request_id"]) == UUID(result.headers["X-Request-ID"])
    assert event["endpoint"] == "/v1/ask" and event["latency_ms"] >= 0
    assert event["top_score"] == 0.82 and event["retrieved_chunks"] == 1
    assert event["answer_status"] == "answered" and event["citations_verified"]


def test_error_sanitization_and_correlation(client):
    ticket = str(uuid4())
    with (
        patch(
            "app.main.connect",
            side_effect=psycopg.OperationalError("private connection"),
        ),
        patch.object(logger, "log") as log,
    ):
        response = client.post(
            f"/v1/tickets/{ticket}/urgent",
            json={"reason": "private ticket"},
            headers=HEADERS,
        )
    assert response.status_code == 503
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    line = log.call_args.args[1]
    assert "private" not in (line + response.text).lower() and ticket not in line
    assert json.loads(line)["endpoint"] == "/v1/tickets/{ticket_id}/urgent"
    invalid = client.post("/v1/tickets", json={"summary": "private"}, headers=HEADERS)
    assert invalid.status_code == 422 and "private" not in invalid.text
    assert invalid.json()["request_id"] != response.json()["request_id"]


def test_unexpected_failure_is_generic(client):
    with patch("app.main.llm_ask", side_effect=RuntimeError("private")):
        result = client.post("/v1/ask", headers=HEADERS, json={"question": "test"})
    assert result.status_code == 500
    assert result.json() == {
        "detail": "Internal server error",
        "request_id": result.headers["X-Request-ID"],
    }


def test_ready_checks_dependencies_and_health_does_not(client):
    with (
        patch("app.main.connect") as db,
        patch("app.main.load_index", return_value=[CHUNK]) as index,
        patch("ollama_client.requests.get") as get,
    ):
        get.return_value.json.return_value = {
            "models": [{"name": "nomic-embed-text:latest"}, {"name": "llama3.2:latest"}]
        }
        assert client.get("/health").status_code == 200
        db.assert_not_called()
        assert client.get("/ready").status_code == 200
        assert get.call_args.kwargs["timeout"] == (2, 3)
        get.return_value.json.return_value = {"models": []}
        assert client.get("/ready").status_code == 503
        index.return_value = []
        assert client.get("/ready").status_code == 503
        db.side_effect = psycopg.OperationalError()
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200


def test_database_retry_only_opens_connection(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://local/test")
    with (
        patch("app.database.sleep"),
        patch("psycopg.connect", side_effect=psycopg.OperationalError()) as attempt,
    ):
        with pytest.raises(psycopg.OperationalError):
            connect()
    assert attempt.call_count == 2
    assert attempt.call_args.kwargs["connect_timeout"] == 3
    assert "statement_timeout" in attempt.call_args.kwargs["options"]
    assert "lock_timeout" in attempt.call_args.kwargs["options"]


@pytest.mark.parametrize("code,attempts", [(429, 2), (503, 2), (400, 1)])
def test_ollama_retries_only_transient_status(code, attempts):
    response = requests.Response()
    response.status_code = code
    with (
        patch("ollama_client.sleep"),
        patch("requests.post", return_value=response) as send,
    ):
        with pytest.raises(requests.HTTPError):
            post("/api/chat", {}, 60)
    assert send.call_count == attempts
    assert send.call_args.kwargs["timeout"] == (3, 60)


def test_ollama_recovers_after_timeout():
    ok = Mock()
    ok.json.return_value = {"embeddings": [[1]]}
    with (
        patch("ollama_client.sleep"),
        patch("requests.post", side_effect=[requests.Timeout(), ok]) as send,
    ):
        assert post("/api/embed", {}, 30) == {"embeddings": [[1]]}
    assert send.call_count == 2


def test_unusable_index_is_a_dependency_error(client, monkeypatch, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{")
    monkeypatch.setattr("retrieval.config.INDEX_PATH", str(path))
    result = client.post("/v1/ask", headers=HEADERS, json={"question": "test"})
    assert result.status_code == 503 and "index" in result.json()["detail"]
