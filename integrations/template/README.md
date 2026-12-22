# Connect another channel to Mini IT Triage

This starter accepts local JSON events and prints plain JSON replies. It runs with Node.js 24 and uses the same [HTTP client](../../static/triage.mjs) as the [Slack simulator](../../static/slack.html) and ticket portal. No npm packages or external messaging account are needed.

## Try it

Start FastAPI and PostgreSQL using the [project instructions](../../README.md). Use a development database and synthetic data. In PowerShell at the repository root, set the same local key as the server. Skip the first command when it is already set in this terminal.

```powershell
$env:MINI_TRIAGE_API_KEY = Read-Host "Local API key"
$env:TRIAGE_BASE_URL = "http://127.0.0.1:8000"
$env:TRIAGE_NAMESPACE = "demo/helpdesk"
node integrations/template/demo.mjs
```

The four replies should have the kinds `created`, `replayed`, `urgent` and `status`, with the same ticket ID. The demo creates one ticket per run and escalates it. It exits unsuccessfully if any invariant fails. Use `python scripts/check_compose.py --with-template` to exercise it inside a disposable stack.

The [line reader](run.mjs) takes one event per line. The [sample file](events.ndjson) includes a question, which requires the configured Ollama model, and two deliveries of one ticket event.

```powershell
Get-Content integrations/template/events.ndjson | node integrations/template/run.mjs
```

The example ID is fixed, so repeating the file replays the same ticket. Invalid input produces a JSON error. The reader processes subsequent lines and exits with a nonzero status if any failed.

## Event contract

Each event has a `type` and a `payload`. Creation also requires a stable string `eventId` on the outer event. Mark bot-generated messages with `bot: true` to avoid reply loops.

| Event type | Payload fields | HTTP call | Reply kind |
| --- | --- | --- | --- |
| `question` | `text` | POST /v1/ask | `answered` with sources, or `abstained` with a reason |
| `ticket.create` | `summary`, `description` | POST /v1/tickets | `created` or `replayed` with the ticket ID |
| `ticket.status` | `ticketId` | GET /v1/tickets/{id} | `status` |
| `ticket.urgent` | `ticketId`, `reason` | POST /v1/tickets/{id}/urgent | `urgent` with the escalation timestamp |

The server supplies a request ID for tracing each HTTP attempt. The creation key identifies the logical operation across attempts. The adapter derives it from a stable installation namespace and the upstream event ID. Use a distinct namespace for each platform and tenant. Keep these values unchanged on redelivery, including after a restart. The backend rejects a changed payload under the same key with HTTP 409.

## Build a new adapter

1. Copy this folder to a sibling such as `integrations/helpdesk/`. Keep the relative import of the shared client.
2. In [adapter.mjs](adapter.mjs), change `normalize` to translate the incoming platform fields and `formatReply` to transform the result into the channel’s preferred representation. Keep trusted credentials and service URLs outside all event payloads.
3. Replace the local reader with an authenticated receiver. Validate the sender, authorize ticket access, ignore bot traffic and persist a delivery before acknowledging it. Send replies only through an authorized channel. Do not expose this local reader as a public webhook.
4. Test a repeated event, a conflicting payload, an unknown ticket, an abstention and a timeout. Copy [the adapter tests](../../tests/template.test.mjs) and adjust the import for your channel.

The shared client bounds request time and blocks redirects. A timeout can occur after a successful write. Retry with the same event ID, cap attempts and correct credentials before retrying a 401. Do not blindly retry a 409. Log request IDs and statuses without recording event bodies, API keys or ticket content. The demo's shared key cannot enforce per-user access.
