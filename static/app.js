"use strict";

const field = id => document.getElementById(id);
const value = id => field(id).value.trim();
let currentKey;
let ticketId;

function append(parent, tag, text, className = "") {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    parent.append(element);
    return element;
}

async function post(path, payload, key) {
    const apiKey = value("key");
    if (!apiKey) throw new Error("Enter your API key first.");
    const headers = {"Content-Type": "application/json", "X-API-Key": apiKey};
    if (key) headers["Idempotency-Key"] = key;
    const response = await fetch(path, {method: "POST", headers, body: JSON.stringify(payload)});
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const detail = typeof data?.detail === "string" ? data.detail : "Request failed";
        throw new Error(response.status + " · " + detail);
    }
    if (!data) throw new Error("The server returned an empty response.");
    return {status: response.status, data};
}

async function run(areaId, buttons, operation) {
    const area = field(areaId);
    buttons.forEach(id => field(id).disabled = true);
    area.className = "";
    area.textContent = "Working…";
    try {
        await operation(area);
    } catch (error) {
        area.className = "error";
        area.textContent = error.message;
    } finally {
        buttons.forEach(id => field(id).disabled = false);
    }
}

field("ask").addEventListener("click", () => run("answer", ["ask"], async area => {
    const question = value("question");
    if (!question) throw new Error("Enter a question.");
    const {data} = await post("/v1/ask", {question});
    if (data.status === "insufficient_evidence") {
        area.textContent = data.reason;
        return;
    }
    if (data.status !== "answered") throw new Error("Unexpected answer status.");
    area.replaceChildren();
    const list = append(area, "ol", "");
    for (const step of data.steps) append(list, "li", step);
    for (const source of data.citations) {
        append(area, "p", source.source_id + "#" + source.chunk_index + " — “" + source.excerpt + "”", "citation");
    }
}));

const ticketButtons = ["create", "retry", "urgent"];

function createTicket(retry) {
    return run("ticket", ticketButtons, async area => {
        field("escalation").hidden = true;
        ticketId = null;
        const summary = value("summary");
        const description = value("description");
        if (!summary || !description) throw new Error("Enter a summary and description.");
        if (!retry) currentKey = crypto.randomUUID();
        // A network failure can occur after the transaction commits.
        field("retry").hidden = false;
        const {status, data} = await post("/v1/tickets", {summary, description}, currentKey);
        if (![200, 201].includes(status) || !data.id) throw new Error("Unexpected ticket response.");
        ticketId = data.id;
        area.textContent = (status === 201 ? "Created ticket " : "Replayed ticket ") + ticketId;
        field("reason").value = "";
        field("outcome").textContent = "";
        field("escalation").hidden = false;
    });
}

field("create").addEventListener("click", () => createTicket(false));
field("retry").addEventListener("click", () => createTicket(true));
field("urgent").addEventListener("click", () => run("outcome", ticketButtons, async area => {
    const reason = value("reason");
    if (!reason || !ticketId) throw new Error("Create a ticket and enter an urgency reason.");
    const {data} = await post("/v1/tickets/" + encodeURIComponent(ticketId) + "/urgent", {reason});
    if (!data.is_urgent) throw new Error("Could not verify urgency.");
    area.textContent = "Marked urgent on " + new Date(data.escalated_at).toLocaleString();
}));
