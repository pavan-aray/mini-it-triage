# Build log

Record the command, expected result, and observed result for each milestone. If a check fails, capture the failure, the change, and the rerun that verifies the fix. Keep evidence free of account details, tokens, and real IT support data.

## 01. Initialize the repository

Defined the intended API behaviors, set the synthetic data boundary, and added ignore rules before adding application configuration.

- Reproduce with `git status --short --branch` and `git log -1 --oneline` after the initial commit. Expected a committed `main` branch with a clean working tree.
- The workspace shell initially failed with Windows error `1920` before starting PowerShell. A workspace command with elevated sandbox execution started successfully, and Git pushed `main` to the private personal repository. No repository files were affected by the failed launches.

## 02. Serve a health response

- Reproduce with `python -m pip install -r requirements-dev.txt` and `python -m pytest -q` in a Python 3.12 environment. Expect one passing test asserting HTTP `200` and `{"status":"ok"}`.
- The first test passed and emitted a Starlette warning about legacy `httpx` support. The development requirements now use `httpx2`, the supported TestClient dependency. A rerun with `python -m pytest -q -W error` passed without warnings. [Starlette TestClient documentation](https://starlette.dev/testclient/)
- A live loopback smoke check started Uvicorn, made an ordinary HTTP request to `GET /health`, and received `200` with `{"status":"ok"}`. The smoke check shut down the server after the request.

## 03. Prepare the ticket creation lab

- Install `requirements-lab.txt` into the development environment. The exercise starts an isolated local Postgres instance and applies `db/schema.sql`.
- `python -m pytest -q -W error exercises/ticket_creation_checks.py -k database_enforces` passed. A duplicate key raised PostgreSQL `UniqueViolation`, and the test found exactly one row for that key.
- The sequential and concurrent API checks both reached FastAPI and failed with HTTP `404` because `POST /v1/tickets` is the implementation exercise. The passing database check proves the uniqueness rule. The API checks will verify how the route handles replay and conflict after it is implemented.

## 04. Implement ticket creation

- Reproduce with `.\.venv\Scripts\python.exe -m pytest -q tests/test_health.py exercises/ticket_creation_checks.py`. Expected 4 passing checks (1 health + 3 ticket-creation).
- The first run failed with `KeyError: 'DATABASE_URL'` on import. Moved the env var read inside the handler and added `psycopg[binary]` to `requirements.txt`.
- The second run failed with `ModuleNotFoundError: No module named 'pytest_postgresql'`. Deleted `exercises/pgserver.py`, which shadowed the real package.
- The third run failed with `UndefinedColumn: column "request_hash"`. Renamed the column in `db/schema.sql` to match the app and tests.
- A rerun produced 4 passed in 13.13s. The sequential retry returned 200 with the original ID, the conflicting payload returned 409, and the concurrent test confirmed exactly one row.

## Task 05 — Ticket lookup, retrieval, generation and browser

### Problem

The ticket creation API needed a way to look up a ticket and help an employee before filing one.

### Implementation

The lookup reads a ticket by UUID. The knowledge pipeline splits three articles, embeds them with Ollama and ranks chunks by cosine similarity. The browser calls the answer and ticket endpoints.

### Why I chose this approach

A small JSON index makes the evidence inspectable. PostgreSQL handles ticket state and uniqueness across processes.

### Tests and observed results

Retrospective review of commit `8278a71` found eight indexed chunks with 768-dimensional vectors. The README recorded a password-reset example. There was no recorded full browser or live model regression run.

### Limitations and trade-offs

Verification was disabled, deleted sources could survive an index refresh, and the browser mislabelled failed requests as replays.

## Task 06 — Reliable RAG

### Problem

Empty retrieval could crash. Partial word matches accepted changed expiry times. Old articles could remain searchable after deletion.

### Implementation

The pipeline skips generation on empty or weak matches. It checks every quote against the named chunk and every step marker against a verified source. Invalid output abstains and Ollama transport failures return 503. Index refresh compares article hashes and chunk text, drops deleted sources and publishes the complete file atomically.

### Why I chose this approach

A one-digit change can alter a policy. Exact matching rejects that change, and keeping sentence punctuation makes extracts easier to check. Refreshing the complete snapshot also handles deletion-only changes.

### Tests and observed results

Fixed test patch targets and isolated the index under a temporary directory. Ran `python -m pytest -q tests retrieval exercises/ticket_creation_checks.py` with PostgreSQL 16.2 over TCP and mocked Ollama. All 34 passed, including the changed-token, missing quote, empty retrieval, deleted article and timeout cases. Local PostgreSQL required `--postgresql-postgres-options="-c unix_socket_directories=''" ` because this workspace blocks Unix sockets.

### Limitations and trade-offs

Exact quotes do not establish that every claim follows from the quote. Strict punctuation and step markers can reject useful answers. Refresh the bundled index with Ollama to pick up punctuation changes. Only one index writer is assumed.

## Task 07 — Evaluation and calibration

### Problem

A plausible answer in a demo cannot show how often the assistant misses evidence, invents facts or declines questions it could answer.

### Implementation

The evaluator runs 6 direct, 6 paraphrased, 5 unsupported and 3 injection cases. Eight separate queries exercise the retrieval threshold. Each case records ranked chunks, scores, the response or error, latency and review evidence.

### Why I chose this approach

Comparing Hit@3, correctness and supported success exposes a system that retrieves well but often declines to answer. The separate calibration set keeps test questions out of threshold selection.

### Tests and observed results

The live run recorded 20 connection errors plus eight calibration failures because no Ollama server was available. The offline word-coverage comparison had 12/12 hits, 7/7 correct extracts on assistant review, 7/7 valid citations and 8/8 correct abstentions. It missed five paraphrases. Thresholds 0.55 and 0.65 tied on the offline calibration set. The [evaluation guide](../evaluation/README.md) gives the commands and failure analysis.

### Limitations and trade-offs

Live model quality, human review and semantic threshold calibration remain open. Word coverage uses a different score scale. Keep the current semantic threshold pending a live comparison.

## Task 08 — Ticket escalation and browser fixes

### Problem

Two employees could escalate the same ticket at once. The browser embedded a shared key, rendered generated HTML and reported failed ticket requests as successful retries.

### Implementation

Added an upgrade script, urgency fields, status and an authenticated escalation endpoint. The browser accepts a key for the current page, renders text through DOM nodes and displays explicit HTTP errors. A retry keeps its original creation key even after a lost response.

### Why I chose this approach

A transaction locks one ticket while checking its state. A second request sees the first committed timestamp. An identical reason returns the original record, while a conflicting reason returns 409 without overwriting it.

### Tests and observed results

The Python suite passed 44 checks against temporary PostgreSQL. A test trigger counted exactly one update in both races. A pre-existing row survived two migration runs. Five checks passed with `node --test tests/client.test.cjs`, covering 401, 409, 500, replay, escalation and literal rendering of markup.

### Limitations and trade-offs

Tests use a simulated DOM. A connected browser was unavailable for interactive verification. A shared API key does not identify individual employees. Ticket closure is a stored state with no new close endpoint.

## Task 09 — Request diagnostics and reliability

### Problem

An employee reporting a failed answer could have seen a weak match, a broken index or an unavailable service. Existing errors gave little evidence.

### Implementation

Middleware creates a request ID and logs a JSON event with route, status, latency and retrieval decisions. Errors share a safe response shape. Readiness checks dependencies separately from liveness. Database and Ollama operations have timeouts and at most one retry for eligible failures.

### Why I chose this approach

Route templates and a fixed field list keep ticket data and credentials out of logs. Retrying connection establishment avoids replaying a database transaction after an uncertain commit.

### Tests and observed results

Ran the Python suite including the PostgreSQL ticket lab. All 54 tests passed. New checks cover log privacy, correlation, corrupt index files, readiness, timeouts, retry limits and safe 500 and 503 responses.

### Limitations and trade-offs

The readiness probe checks model installation without running inference. Read timeouts apply per attempt. Logs go to stderr and require external collection for historical searches.

## Task 07 follow-up — Run and review a live benchmark

### Problem

A disconnected Ollama server produced 28 connection failures and no gradeable answers. Re-running a benchmark could overwrite prior review work.

### Implementation

The `--live` command checks both models, syncs an isolated index, records each decision, prints calibration counts and saves the report before interactive grading. Existing reports require a fresh path or review mode.

### Why I chose this approach

Keep inference, service errors and reviewer judgement separate. A reviewer can resume without paying the latency cost of another generation pass.

### Tests and observed results

All 56 Python checks passed, including a simulated 28-query run and a resumed review with zero extra model calls. The offline rerun retrieved 12/12 targets and returned seven extracts. A fresh connection attempt recorded 20 test and eight calibration connection errors in the live-mode diagnostic report. The new preflight caught the outage before running the batch.

### Limitations and trade-offs

The simulated test verifies control flow. Real response quality and semantic calibration still require a reachable Ollama with both models installed.

## Task 10 — Containers and CI

### Problem

Local environments differed in runtime packages, database setup and whether data survived service replacement.

### Implementation

Separated runtime and test dependencies. Added a non-root Python image, a Compose stack with PostgreSQL 16 and named volumes, a startup migration step and a disposable persistence test. CI runs the suites and recreates the containers on a standard Linux runner.

### Why I chose this approach

The browser and API share one origin. The host keeps its Ollama models, and the test job can exercise ticket persistence without inference or credentials from the repository.

### Tests and observed results

Installed the declared development dependencies in an isolated directory. All 56 Python tests and five Node tests passed. Parsed both YAML files. A real Uvicorn and PostgreSQL restart preserved a ticket, its urgency timestamp and the original creation key. The log check found no synthetic ticket values or credentials.

### Limitations and trade-offs

Docker is absent in the development workspace. Actual container recreation and a hosted CI run remain unverified. The account-wide Actions allowance was unavailable. This branch push does not start the workflow.

## Task 07 — Investigate zero answers in the first live run

### Problem

The December 22 run found the correct source first in all 12 supported cases. Eleven generations failed evidence checks and the model declined one. There were no returned answers to grade.

### Implementation

Preserved the reported scores and timings in [the first live report](../evaluation/runs/ollama-2026-12-22.json). Ollama now selects numbered sentences using a bounded JSON schema. Python constructs each step and citation directly from those sentences and runs the original verifier. The evaluator reports individual decisions and offers a five-question smoke test.

### Why I chose this approach

Removing model-authored source IDs, offsets and quotations reduces copying errors while preserving the exact-match rule. The retrieval threshold stays at 0.55 so the next run isolates the effect of changing generation.

### Tests and observed results

Recomputed all reported metrics and calibration decisions. All 70 Python tests and five Node tests passed. The new tests exercise the response parser, source mapping, malformed and out-of-range IDs, refusal and the smoke-test command with simulated Ollama responses. [The earlier main-branch CI run](https://github.com/pavan-aray/mini-it-triage/actions/runs/51133116298) also passed container recreation and persistence checks.

### Limitations and trade-offs

The original report did not retain rejected generations, so the specific error behind each rejection remains unknown. The new answers quote selected sentences and may miss context or select unrelated facts. The new method still needs a live rerun and manual review.

## Task 07 — Distinguish correct quotes from relevant answers

### Problem

All five [smoke responses](../evaluation/runs/smoke-2026-12-22.json) copied the second candidate sentence. Each was a valid quote, yet none supplied the required answer or refusal. The saved score was 40% because D2 and P3 received credit for related advice.

### Implementation

Removed the numbered example and sentence selector. Llama now judges whether the top passage alone answers the question. Python returns that entire passage with a verified citation on explicit approval. A small set of rules refuses overt instruction overrides. The review screen shows expected and returned facts together and automatically fails an answer where abstention was required.

### Why I chose this approach

All 12 supported cases in the initial benchmark had the correct chunk at rank one. A binary decision eliminates the sentence numbering error and preserves the context of short instructions. The retrieval threshold stays at 0.55.

### Tests and observed results

Recomputed the submitted metrics and the stricter review separately. Ran 76 Python tests and five Node checks successfully. Tests used the recorded source rankings and simulated model verdicts to check correct extraction, rejected passages, malformed output, instruction overrides and grading.

### Limitations and trade-offs

The model may still approve a related passage or miss a paraphrase. The override rules are narrow. A useful lower-ranked passage will be missed. The new method has not yet been tested on live Ollama.

## Task 07 — Recover useful answers after the judge declined every question

### Problem

In the [second smoke run](../evaluation/runs/judge-smoke-2026-12-22.json), all three supported questions had the right source at rank one. The judge declined every question it saw. Two correct abstentions masked zero supported success.

### Implementation

Added a default extractive method with a minimum similarity, a strong-match threshold and a lead over the second result. Kept the previous judge as a separate comparison mode. Added a replay command, recorded the original smoke results and implemented noninteractive reuse of exact previously reviewed responses.

### Why I chose this approach

The knowledge base has short, curated passages. Direct quotation makes the decision reproducible from the saved rankings. A 0.65 cutoff alone would lose two paraphrases. The lead recovers one while preserving all eight calibration decisions.

### Tests and observed results

Ran 88 Python and five Node checks. The [replay](../evaluation/runs/extractive-replay.json) returned passages with the expected facts for 11/12 supported questions on assistant review. All 11 citations matched, and all 8 negative cases produced abstentions. The remaining miss was P6. The replay does not measure inference latency.

### Limitations and trade-offs

The replay reuses the development questions. The thresholds may be too permissive on a new corpus. A fresh unseen evaluation is needed for an independent estimate. The live path still uses Ollama embeddings and has not been timed for this change.

## Task 11 — Simulated Slack client

### Problem

The ticket form demonstrated one consuming application. A chat user also needs answers, sources, follow-up tickets and escalation without leaving the conversation.

### Implementation

Added a local #it-help simulator at `/static/slack.html`. It parses questions and commands, calls the four authenticated endpoints, shows source excerpts and offers ticket actions. A user must confirm the ticket or issue an explicit command. A retry uses the original event UUID and payload.

### Why I chose this approach

The simulator exercises the same HTTP and PostgreSQL contract as the portal. The chat layer handles input and presentation. Retrieval, quote verification, duplicate protection and escalation stay on the server.

### Tests and observed results

All 88 Python and 17 JavaScript checks passed. A local HTTP test ran the chat adapter against Uvicorn and a temporary PostgreSQL instance. Two concurrent deliveries returned one creation and one replay with the same ID. Lookup, escalation, an unchanged timestamp on retry, changed-payload conflicts and rejected credentials passed. An embedding stub exercised both answer and abstention paths.

### Limitations and trade-offs

Conversation state lasts for one page session. The demo has no live Slack transport or employee identity mapping. UI tests exercised a simulated DOM. A real Slack app would need authenticated events, per-user authorization and durable delivery tracking.

## Task 12 — Reusable integration template

### Problem

New consumers could duplicate API behavior and accidentally generate a new ticket on each delivery attempt.

### Implementation

The portal, simulated Slack channel and Node.js starter share a transport for authentication, request validation, timeouts, response types and request IDs. The [template](../integrations/template/README.md) translates incoming events and formats outgoing replies. It includes a JSON-lines runner, sample events and an executable ticket demo.

### Why I chose this approach

A stable namespace plus a provider event ID maps to one creation UUID even after a process restart. Excluding the mutable ticket fields from that key allows the API to detect conflicting retries. The server remains responsible for atomic writes and escalation rules.

### Tests and observed results

All 88 Python and 23 JavaScript tests passed. In the local HTTP check, independent Node processes replayed the same file against one PostgreSQL database and received the same ticket ID. Malformed input produced errors without blocking the next event. The demo verified creation, replay, escalation and lookup. CI now checks the packaged simulator assets and runs the demo against a disposable Compose stack.

### Limitations and trade-offs

The line reader accepts trusted local input. A network receiver still needs platform authentication, authorization and durable delivery management. The HTTP checks used an embedding stub. Docker and a live browser were unavailable for this branch.
