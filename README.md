# Mini IT Triage

Mini IT Triage is a local help-desk demo built with FastAPI, Ollama, and PostgreSQL. Ask a question about a synthetic knowledge base, review the matching troubleshooting passage and citation, and create a follow-up ticket. The browser and API use the same backend.

## Try the Slack simulator

Start the API as described below. Open [#it-help](http://127.0.0.1:8000/static/slack.html) and enter your local API key. This is a local chat interface. It never sends data to Slack. Tickets are real records in the project's PostgreSQL database, so use synthetic examples.

| Message | Result |
| --- | --- |
| `@Dottie How long is the password reset token valid?` | Shows a cited answer or an abstention. Plain questions and `/ask` work too. |
| `/ticket VPN drops after sleep \| Reconnect fails during a meeting` | Creates a ticket and returns its ID. |
| `/status <ticket-id>` | Reads the saved ticket status. |
| `/urgent <ticket-id> \| Customer meeting blocked` | Marks the ticket urgent using the supplied reason. |
| `/help` | Shows the command guide locally. |

For a quick demo, ask a question and select **Open a ticket**. Check the summary and description before submitting. Choose **Replay event** to resend the original payload and UUID. Both responses should show one ticket ID. Choose **Mark as urgent**, supply a reason, then **Check status**. Refreshing the page clears the chat and key. The ticket persists and can be retrieved by ID.

## Reuse the integration

The portal, simulator and [Node.js starter](integrations/template/README.md) share [one HTTP client](static/triage.mjs). To exercise a second channel without a browser, start the API and set `MINI_TRIAGE_API_KEY` in the current terminal. From the repository root, run the following with Node.js 24.

```powershell
node integrations/template/demo.mjs
```

This creates one synthetic ticket, replays the same event, marks the ticket urgent and checks the saved state. Each run uses a fresh ID and leaves one urgent demo ticket in the configured database. It needs no model inference. To test with an isolated disposable database, run `python scripts/check_compose.py --with-template` instead.

## Run with Docker Compose

For a local Windows demo, start Docker Desktop and Ollama with nomic-embed-text installed. In PowerShell at the project root, set a local API key and a separate database password. Use the same database password on subsequent starts because the database volume persists.

```powershell
$env:MINI_TRIAGE_API_KEY = Read-Host "Local API key"
$env:POSTGRES_PASSWORD = Read-Host "Local database password"
docker compose up -d --build --wait
docker compose exec api python -m retrieval.cli
Invoke-RestMethod http://127.0.0.1:8000/ready
```

Open the [browser demo](http://127.0.0.1:8000/static/index.html). Compose starts FastAPI and PostgreSQL. It applies the schema and migrations at startup. The API uses [host.docker.internal](https://docs.docker.com/desktop/features/networking/networking-how-tos/) for host Ollama. If readiness fails, check `docker compose logs api`, `ollama list` and [Ollama network settings](https://docs.ollama.com/faq). Keep the service private. A container cannot use its own localhost to reach the host.

The knowledge volume starts with the bundled index. Run the retrieval command above to sync changed articles after rebuilding. `docker compose down` preserves the database and index. Avoid deleting volumes that contain tickets you need.

### CI and persistence

Run `python scripts/check_compose.py` with Docker running. It uses its own temporary project, random port and credentials. It creates and escalates a ticket, recreates both containers, verifies the saved ticket, timestamp, idempotent retry and knowledge volume, then cleans up that project. It needs no Ollama models.

The [CI workflow](.github/workflows/ci.yml) runs Python, PostgreSQL, Node and Compose checks on pull requests targeting main and pushes to main. A single Ubuntu job has a ten-minute timeout and cancels superseded runs. For a private repository check [account usage](https://github.com/settings/billing/usage) before running it. The timeout caps each job and cannot guarantee a free monthly total.

## Run locally without Docker

You’ll need Python 3.12, Ollama, and PostgreSQL with `psql` and `createdb` available. Start the Ollama desktop app or run `ollama serve` in a separate terminal. Then run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
ollama pull nomic-embed-text
```

The app uses Ollama on port `11434`.

Create the local database once and apply the ticket schema. Replace `YOUR_PASSWORD` with your local PostgreSQL password.

```powershell
createdb -h 127.0.0.1 -U postgres mini_it_triage
$env:DATABASE_URL = 'postgresql://postgres:YOUR_PASSWORD@127.0.0.1:5432/mini_it_triage'
$env:MINI_TRIAGE_API_KEY = Read-Host "Enter a local API key"
psql "$env:DATABASE_URL" -v ON_ERROR_STOP=1 -f db/schema.sql
psql "$env:DATABASE_URL" -v ON_ERROR_STOP=1 -f db/migrations/001_ticket_urgency.sql
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open the [browser demo](http://127.0.0.1:8000/static/index.html) or [Swagger UI](http://127.0.0.1:8000/docs). Enter the same key in the browser. Use synthetic questions and tickets.

## Ask a question

In a second PowerShell window, set `$env:MINI_TRIAGE_API_KEY` to the same key and ask the same VPN question used by the retrieval demo. The final command prints the returned JSON.

```powershell
$result = Invoke-RestMethod -Method Post `
  -Uri 'http://127.0.0.1:8000/v1/ask' `
  -Headers @{ 'X-API-Key' = $env:MINI_TRIAGE_API_KEY } `
  -ContentType 'application/json' `
  -Body (@{ question = 'My VPN drops after sleep' } | ConvertTo-Json)
$result | ConvertTo-Json -Depth 10
```

The default extractive method uses Ollama to embed the question and returns an exact knowledge passage when the retrieval scores meet the criteria below. To compare with the previous model judge, install `llama3.2` and set `$env:TRIAGE_ANSWER_MODE = 'judge'` before starting the server or evaluator. In judge mode a negative or malformed model verdict always leads to abstention.

An `answered` response includes steps and citations with a source ID, chunk index, and excerpt. An `insufficient_evidence` response includes a reason. Each step must reference a numbered source with a nonempty, verbatim quote from that exact source and chunk. Failed verification returns an abstention. Reviewers still need to check that the passage answers the question. Ollama connection failures return HTTP 503.

## API

Send `X-API-Key` on each `/v1` request. For ticket creation, also send a UUID as the `Idempotency-Key` header.

| Method and path | Request and result |
| --- | --- |
| `GET /health` | Public service check. Returns `200` with `{"status":"ok"}`. |
| `POST /v1/ask` | Accepts `{"question":"..."}` and returns a structured answer or an abstention. |
| `POST /v1/tickets` | Accepts `{"summary":"...","description":"..."}`. Returns `201` with a new ticket ID, `200` with the original ID for an identical replay, or `409` if the payload changes under the same key. |
| `GET /v1/tickets/{ticket_id}` | Returns the ticket, status and urgency fields. An unknown ID returns `404`. |
| `POST /v1/tickets/{ticket_id}/urgent` | Send `{"reason":"Unable to work during a customer meeting"}`. Returns `200` on first use and identical retries. A different reason or closed ticket returns `409`. |

For an existing database apply [the migration](db/migrations/001_ticket_urgency.sql) before starting the new API. Existing tickets default to open and non-urgent. After creating a ticket, enter an urgency reason and select **Mark as Urgent**. A PostgreSQL row lock serializes escalations and preserves the first timestamp.

To see idempotency in the browser, create a ticket and select **Retry (same key)**. The retry reuses the original key. PostgreSQL's unique constraint and an atomic insert keep the ticket to one row, even when requests overlap.

## How retrieval works

The app splits the [synthetic support articles](retrieval/articles.py) into chunks and stores their embeddings and source metadata in a [JSON index](retrieval/index.json) included in the repo. Each question is embedded with `nomic-embed-text`, ranked by cosine similarity, and checked against a minimum score of `0.55`. The evaluator records the top three matches. In extractive mode the top score must also reach 0.65 or exceed the runner-up by at least 0.11. The lead helps distinguish a clear match from a weak cluster. The server rejects explicit instruction overrides and verifies quotes in both modes. A high retrieval score can still select an unrelated passage.

Run `.\.venv\Scripts\python.exe -m retrieval.cli` to print the ranked matches for the demo question. After editing an article, run this command to rebuild the index.

```powershell
.\.venv\Scripts\python.exe -c "from retrieval.articles import ARTICLES; from retrieval.pipeline import build_index; build_index(ARTICLES)"
```

The index builder checks hashes and chunk text, reuses unchanged sources and removes deleted articles. Run the CLI once to refresh the original index after the punctuation fix.

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests retrieval exercises/ticket_creation_checks.py
node --test tests/*.test.cjs tests/*.test.mjs
```

The ticket checks use a temporary PostgreSQL server and cover the unique key, sequential replay, changed-payload conflict, and concurrent retries. See the [build log](docs/build-log.md) for recorded results and the [ticket lab](docs/ticket-lab.md) for the implementation walkthrough.

## Evaluate answer quality

Run `python -m evaluation.replay` to repeat the [recorded comparison](evaluation/runs/extractive-replay.json) without inference. For a fresh 20-case run with Ollama, use the following command.

```powershell
python -m evaluation.evaluate --live --reuse-reviews --output evaluation/extractive-live.json
```

This runs without prompts and reuses prior assistant reviews only for identical questions, rubrics and responses. Changed answers remain ungraded. The [evaluation guide](evaluation/README.md) explains the limits of this comparison.

## Investigating failed requests

`GET /health` only checks that the process responds. `GET /ready` checks API key configuration, the ticket schema, a usable index and the models required for the selected mode. Readiness returns 503 when a dependency is unavailable.

Match the `X-Request-ID` response header or the error body's `request_id` to the JSON log on stderr. Check the route, latency and status. For answers, inspect the retrieval score and decision to distinguish a weak match, model abstention, invalid evidence and an outage. The logger omits query strings, bodies, credentials and exception messages. Start Uvicorn with `--no-access-log` to avoid duplicate raw URL logs.

PostgreSQL has a three-second connection timeout, five-second statement timeout and two-second lock timeout. Only connection establishment can retry once. Ollama uses a three-second connection timeout and read timeouts of 30 seconds for embeddings and 60 seconds for chat. Transient failures retry once. Set `OLLAMA_BASE_URL` or `INDEX_PATH` to override the local defaults.
