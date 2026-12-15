# Ticket creation lab

Build `POST /v1/tickets` in the FastAPI app. The provided [schema](../db/schema.sql) gives Postgres a unique constraint on `idempotency_key`. Your implementation decides how to validate the request and use that constraint inside a transaction.

## Run the checks

Use the same Python 3.12 virtual environment as the health milestone. From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lab.txt
.\.venv\Scripts\python.exe -m pytest -q exercises/ticket_creation_checks.py
```

The checks use a temporary local Postgres instance and stop it after the run. The database constraint check should pass immediately. The two API checks are opt-in and should fail with HTTP `404` before the route exists. Use this lab with fictional tickets only.

## API contract

- Accept `summary` and `description` as nonempty strings in a JSON body. Read `X-API-Key` and compare it with `MINI_TRIAGE_API_KEY`. Return `401` if the key is missing or invalid.
- Require a UUID in the `Idempotency-Key` header. Use `DATABASE_URL` to connect to Postgres. Generate the ticket UUID on the server.
- Return `201` with a JSON `id` for the first successful request. An identical replay returns `200` with the same `id`. Reusing the key with different input returns `409`.
- Record a SHA-256 fingerprint of the validated request so you can compare two payloads. Use an atomic insert guarded by the unique constraint to decide which request owns the key. Commit the database change before returning a successful creation.

First get the sequential check to pass. Then run both checks and inspect the database row asserted by the concurrent test. Both requests cross a barrier before submitting, so the check can catch a route that checks for a row and then inserts it as separate, unprotected operations.

In the build log, explain what the client should do if the insert commits and the HTTP response never arrives. Include the test command and actual output after the implementation passes.
