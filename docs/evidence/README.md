# Verification evidence

## Local baseline

- Python 3.12. `python -m pytest -q -W error` exited successfully with one passing health test.
- An ordinary HTTP request to a temporary local Uvicorn server returned `200` and `{"status":"ok"}` from `GET /health`.

## Ticket lab baseline

- A temporary local Postgres server rejected a second insert with the same idempotency key. A read through a new connection found exactly one row.
- The two API checks currently reach a `404` for `POST /v1/tickets`. They will verify sequential and concurrent replays after the route is implemented.

Add the ticket API verification, RAG evaluation, and redacted hosting screenshots here after the corresponding milestones run.
