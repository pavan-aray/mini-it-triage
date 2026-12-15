# Mini IT Triage

Mini IT Triage is a standalone IT support demo for exploring a service that could be called by multiple clients. It uses fictional support articles, questions, and tickets. The project uses only personal development resources and synthetic data.

The first milestone is a ticket API that preserves one ticket when a client retries a request. Later milestones will add semantic search, evidence-backed answers, a JavaScript support console, and a short hosted demonstration.

## Run the starter

From the repository root in PowerShell with Python 3.12 installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

With the server running, open [the health endpoint](http://127.0.0.1:8000/health) or [the API docs](http://127.0.0.1:8000/docs).

The local health check is verified. The [ticket creation lab](docs/ticket-lab.md) defines the first feature to implement and includes checks against local Postgres. See [verification evidence](docs/evidence/README.md) for recorded results.

## Behaviors to verify

- The API answers a health request.
- A valid ticket request creates one persistent ticket. Retrying the same request returns the same ticket ID, including when requests overlap.
- The service returns cited steps when the knowledge base supports them and abstains when it lacks evidence.
- A browser client and an API client can use the same service. Ticket state survives an application restart.

See the [build log](docs/build-log.md) for implementation notes, commands, and measured results.
