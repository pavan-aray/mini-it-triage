// Copy this directory inside integrations/ and change the input and output
// mappings for your channel. Keep credentials in the hosting process.
import {createHash} from "node:crypto";
import {createTriageClient, TriageError} from "../../static/triage.mjs";

function identifier(value, label) {
    if (typeof value !== "string" || !value.trim() || value.length > 256) {
        throw new TriageError("Missing or invalid " + label + ".");
    }
    return value;
}

// A name-based UUIDv8 for a stable upstream delivery ID. Never include mutable
// ticket fields here: a changed payload under the same ID must reach HTTP 409.
export function creationKey(namespace, eventId) {
    const name = JSON.stringify(["triage.create", identifier(namespace, "namespace"),
        identifier(eventId, "event ID")]);
    const bytes = createHash("sha256").update(name).digest().subarray(0, 16);
    bytes[6] = (bytes[6] & 0x0f) | 0x80;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = bytes.toString("hex");
    return [hex.slice(0,8), hex.slice(8,12), hex.slice(12,16),
        hex.slice(16,20), hex.slice(20)].join("-");
}

// Boundary 1: translate a trusted, authorized channel event to a triage action.
export function normalize(event, namespace) {
    const payload = event?.payload ?? {};
    switch (event?.type) {
        case "question":
            return {action:"ask", question:payload.text};
        case "ticket.create":
            return {action:"create", eventId:creationKey(namespace, event.eventId),
                summary:payload.summary, description:payload.description};
        case "ticket.status":
            return {action:"status", ticketId:payload.ticketId};
        case "ticket.urgent":
            return {action:"urgent", ticketId:payload.ticketId, reason:payload.reason};
        default:
            throw new TriageError("Unknown event type.");
    }
}

// Boundary 2: replace this mapping with your channel's reply format.
// Treat the output as plain data. Never evaluate server or user text as HTML.
export function formatReply({kind, data, requestId}) {
    const result = {ok:true, kind, requestId};
    switch (kind) {
        case "answered":
            return {...result, text:data.steps.join("\n"), sources:data.citations};
        case "abstained":
            return {...result, text:data.reason};
        case "created":
        case "replayed":
            return {...result, ticketId:data.id};
        case "status":
        case "urgent":
            return {...result, ticketId:data.id, status:data.status,
                urgent:data.is_urgent, escalatedAt:data.escalated_at};
        default:
            throw new TriageError("Unexpected result.");
    }
}

export function createAdapter({namespace, send}) {
    identifier(namespace, "namespace");
    return async function handle(event) {
        if (event?.bot === true) return {ok:true, kind:"ignored"};
        try {
            const command = normalize(event, namespace);
            return formatReply(await send(command));
        } catch (error) {
            if (!(error instanceof TriageError)) throw error;
            // A transport error may hide a committed write. The caller can
            // redeliver the same event. Never generate a new ID on retry.
            return {
                ok:false, kind:"error", status:error.status, requestId:error.requestId,
                retryable:error.retryable, message:error.message
            };
        }
    };
}

export function fromEnvironment(env = process.env) {
    let url;
    try {
        url = new URL(env.TRIAGE_BASE_URL || "http://127.0.0.1:8000");
    } catch {
        throw new TriageError("Invalid TRIAGE_BASE_URL.");
    }
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.username || url.password || url.search || url.hash ||
        !(url.protocol === "https:" || (local && url.protocol === "http:"))) {
        throw new TriageError("Use a trusted HTTPS API URL or local loopback HTTP.");
    }
    return createAdapter({
        namespace:env.TRIAGE_NAMESPACE || "local-demo",
        send:createTriageClient({baseUrl:url.href, getApiKey:()=>env.MINI_TRIAGE_API_KEY})
    });
}
