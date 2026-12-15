from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pgserver
import psycopg
import pytest
from fastapi.testclient import TestClient


EXAMPLE_TICKET = {
    "summary": "Demo VPN disconnects",
    "description": "The connection drops after the laptop wakes.",
}


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("mini-it-triage-postgres")
    database = pgserver.get_server(data_dir, cleanup_mode="stop")
    try:
        url = database.get_uri()
        schema = Path(__file__).resolve().parents[1] / "db" / "schema.sql"
        with psycopg.connect(url) as connection:
            connection.execute(schema.read_text(encoding="utf-8"))
        yield url
    finally:
        database.cleanup()


@pytest.fixture
def ticket_app(database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("MINI_TRIAGE_API_KEY", "ticket-lab-test-key")

    from app.main import app

    return app


@pytest.fixture
def headers():
    return {"X-API-Key": "ticket-lab-test-key", "Idempotency-Key": str(uuid4())}


def test_database_enforces_one_row_per_idempotency_key(database_url):
    key = uuid4()
    insert = """
        INSERT INTO tickets (id, idempotency_key, request_hash, summary, description)
        VALUES (%s, %s, %s, %s, %s)
    """
    ticket = (uuid4(), key, "demo-fingerprint", "Demo VPN", "Disconnects after wake")
    duplicate = (uuid4(), *ticket[1:])

    with psycopg.connect(database_url) as connection:
        connection.execute(insert, ticket)
    with pytest.raises(psycopg.errors.UniqueViolation):
        with psycopg.connect(database_url) as connection:
            connection.execute(insert, duplicate)
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            "SELECT id FROM tickets WHERE idempotency_key = %s", (key,)
        ).fetchall()

    assert rows == [(ticket[0],)]


def test_ticket_retry_returns_the_existing_id(ticket_app, database_url, headers):
    with TestClient(ticket_app) as client:
        created = client.post("/v1/tickets", json=EXAMPLE_TICKET, headers=headers)
        replay = client.post("/v1/tickets", json=EXAMPLE_TICKET, headers=headers)
        changed = {**EXAMPLE_TICKET, "summary": "Different issue"}
        conflict = client.post("/v1/tickets", json=changed, headers=headers)

    assert created.status_code == 201
    assert replay.status_code == 200
    assert replay.json()["id"] == created.json()["id"]
    assert conflict.status_code == 409
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            "SELECT id FROM tickets WHERE idempotency_key = %s",
            (headers["Idempotency-Key"],),
        ).fetchall()
    assert [str(row[0]) for row in rows] == [created.json()["id"]]


def test_concurrent_ticket_retries_create_one_row(ticket_app, database_url, headers):
    ready = Barrier(2, timeout=10)

    def submit_ticket():
        with TestClient(ticket_app) as client:
            ready.wait()
            return client.post("/v1/tickets", json=EXAMPLE_TICKET, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(submit_ticket) for _ in range(2)]
        responses = [request.result(timeout=20) for request in requests]

    assert sorted(response.status_code for response in responses) == [200, 201]
    ticket_ids = {response.json()["id"] for response in responses}
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            "SELECT id FROM tickets WHERE idempotency_key = %s",
            (headers["Idempotency-Key"],),
        ).fetchall()
    assert len(rows) == 1
    assert ticket_ids == {str(rows[0][0])}
