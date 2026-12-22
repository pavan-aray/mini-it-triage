// The adapter owns the user interface. This module owns the HTTP contract.
const UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;

export class TriageError extends Error {
    constructor(message, status = 0, requestId = null, retryable = false) {
        super(message);
        this.name = "TriageError";
        this.status = status;
        this.requestId = requestId;
        this.retryable = retryable;
    }
}

function required(value, name) {
    if (typeof value !== "string" || !value.trim()) throw new TriageError("Enter " + name + ".");
    return value.trim();
}

function uuid(value, name) {
    if (typeof value !== "string" || !UUID.test(value)) {
        throw new TriageError(name + " must be a UUID.");
    }
    return value;
}

function route(event) {
    switch (event?.action) {
        case "ask":
            return {path: "/v1/ask", body: {question: required(event.question, "a question")}};
        case "create":
            return {
                path: "/v1/tickets",
                key: uuid(event.eventId, "Event ID"),
                body: {
                    summary: required(event.summary, "a summary"),
                    description: required(event.description, "a description")
                }
            };
        case "status":
            return {path: "/v1/tickets/" + uuid(event.ticketId, "Ticket ID")};
        case "urgent":
            return {
                path: "/v1/tickets/" + uuid(event.ticketId, "Ticket ID") + "/urgent",
                body: {reason: required(event.reason, "an urgency reason")}
            };
        default:
            throw new TriageError("Unknown action.");
    }
}

function resultKind(event, status, data) {
    if (status === 200 && event.action === "ask") {
        if (data?.status === "insufficient_evidence" && typeof data.reason === "string") return "abstained";
        if (data?.status === "answered" && Array.isArray(data.steps) && data.steps.length &&
            data.steps.every(s => typeof s === "string" && s.trim()) &&
            Array.isArray(data.citations) && data.citations.length &&
            data.citations.every(c => typeof c?.source_id === "string" &&
                Number.isInteger(c.chunk_index) && typeof c.excerpt === "string" && c.excerpt.trim())) {
            return "answered";
        }
    }
    if (!UUID.test(data?.id)) return null;
    if (event.action === "create") {
        if (status === 201) return "created";
        if (status === 200) return "replayed";
    }
    if (status !== 200 || data.id !== event.ticketId?.toLowerCase()) return null;
    if (event.action === "status" && ["open","closed"].includes(data.status) &&
        typeof data.summary === "string" && typeof data.is_urgent === "boolean") return "status";
    if (event.action === "urgent" && data.is_urgent === true && data.escalated_at) return "urgent";
    return null;
}

// Read the key on each call so a failed command can be retried after correcting it.
export function createTriageClient({getApiKey, baseUrl = "", fetchImpl = globalThis.fetch, timeoutMs = 90000}) {
    return async function send(event) {
        const {path, body, key} = route(event);
        const headers = {"X-API-Key": required(getApiKey(), "your API key")};
        if (body) headers["Content-Type"] = "application/json";
        if (key) headers["Idempotency-Key"] = key;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        try {
            const response = await fetchImpl(baseUrl.replace(/\/$/, "") + path, {
                method: body ? "POST" : "GET", headers,
                body: body ? JSON.stringify(body) : undefined,
                signal: controller.signal, credentials: "omit", redirect: "error"
            });
            const {status} = response;
            const data = await response.json().catch(() => null);
            const requestId = response.headers?.get("X-Request-ID") || data?.request_id || null;
            if (!response.ok) {
                const detail = typeof data?.detail === "string" ? data.detail : "Request failed";
                throw new TriageError(status + " · " + detail, status, requestId,
                    [401, 408, 429, 500, 502, 503, 504].includes(status));
            }
            const kind = resultKind(event, status, data);
            if (!kind) throw new TriageError("Unexpected API response.", status, requestId, true);
            return {kind, status, data, requestId};
        } catch (error) {
            if (error instanceof TriageError) throw error;
            const message = controller.signal.aborted ? "The request timed out." : "Could not reach the triage API.";
            throw new TriageError(message, 0, null, true);
        } finally {
            clearTimeout(timer);
        }
    };
}
