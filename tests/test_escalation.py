from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app
from exercises.ticket_creation_checks import (
    EXAMPLE_TICKET,
    SCHEMA,
    database_url,
    headers,
    postgresql,
    postgresql_proc,
    ticket_app,
)


@pytest.fixture
def ticket(ticket_app, headers):
    with TestClient(ticket_app) as client:
        created = client.post("/v1/tickets", headers=headers, json=EXAMPLE_TICKET)
        assert created.status_code == 201
        yield client, "/v1/tickets/" + created.json()["id"]


def test_first_and_repeated_escalation(ticket, headers):
    client, url = ticket
    before = client.get(url, headers=headers).json()
    assert before["status"] == "open" and not before["is_urgent"]
    first = client.post(
        url + "/urgent", headers=headers, json={"reason": "  Meeting  "}
    )
    replay = client.post(url + "/urgent", headers=headers, json={"reason": "Meeting"})
    assert first.status_code == replay.status_code == 200
    saved = client.get(url, headers=headers).json()
    assert saved == first.json() == replay.json()
    assert saved["is_urgent"] and saved["urgency_reason"] == "Meeting"
    assert saved["escalated_at"] is not None
    conflict = client.post(
        url + "/urgent", headers=headers, json={"reason": "Customer blocked"}
    )
    assert conflict.status_code == 409
    assert client.get(url, headers=headers).json() == saved


def test_rejections(ticket, headers, database_url):
    client, url = ticket
    endpoint = url + "/urgent"
    payload = {"reason": "Meeting"}
    assert (
        client.post(endpoint, headers={"X-API-Key": "wrong"}, json=payload).status_code
        == 401
    )
    assert (
        client.post(
            f"/v1/tickets/{uuid4()}/urgent", headers=headers, json=payload
        ).status_code
        == 404
    )
    assert (
        client.post(endpoint, headers=headers, json={"reason": " "}).status_code == 422
    )
    with psycopg.connect(database_url) as conn:
        conn.execute("UPDATE tickets SET status = 'closed'")
    assert client.post(endpoint, headers=headers, json=payload).status_code == 409
    assert client.get(url, headers=headers).json()["is_urgent"] is False


@pytest.mark.parametrize(
    "reasons,expected",
    [
        (["Meeting", "Meeting"], [200, 200]),
        (["Meeting", "Deadline"], [200, 409]),
    ],
)
def test_one_transition_under_concurrency(
    ticket, headers, database_url, reasons, expected
):
    client, url = ticket
    with psycopg.connect(database_url) as conn:
        conn.execute("""
            CREATE TABLE transitions (ticket_id UUID);
            CREATE FUNCTION count_change() RETURNS trigger AS $$
            BEGIN
                INSERT INTO transitions VALUES (NEW.id);
                RETURN NEW;
            END $$ LANGUAGE plpgsql;
            CREATE TRIGGER audit AFTER UPDATE ON tickets
            FOR EACH ROW EXECUTE FUNCTION count_change();
        """)
    ready = Barrier(2, timeout=10)

    def submit(reason):
        ready.wait()
        return client.post(url + "/urgent", headers=headers, json={"reason": reason})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, reasons))
    assert sorted(r.status_code for r in results) == expected
    saved = client.get(url, headers=headers).json()
    assert all(r.json() == saved for r in results if r.status_code == 200)
    with psycopg.connect(database_url) as conn:
        assert conn.execute("SELECT count(*) FROM transitions").fetchone() == (1,)


def test_migration_preserves_existing_ticket(database_url):
    migration = (SCHEMA.parent / "migrations/001_ticket_urgency.sql").read_text()
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("""ALTER TABLE tickets DROP COLUMN status, DROP COLUMN is_urgent,
                        DROP COLUMN escalated_at, DROP COLUMN urgency_reason""")
        original = conn.execute("""
            INSERT INTO tickets (idempotency_key, request_hash, summary, description)
            VALUES (gen_random_uuid(), 'hash', 'old', 'existing row') RETURNING id""").fetchone()[
            0
        ]
        conn.execute(migration)
        conn.execute(migration)
        assert conn.execute("""
            SELECT id, summary, status, is_urgent, urgency_reason, escalated_at FROM tickets
        """).fetchone() == (original, "old", "open", False, None, None)
