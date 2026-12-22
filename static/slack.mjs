import {createTriageClient, TriageError} from "./triage.mjs";
import {guide, parseMessage} from "./slack-commands.mjs";

export function bindChat(doc, send = createTriageClient({getApiKey: () => doc.getElementById("key").value})) {
    const get = id => doc.getElementById(id);
    const history = get("history");
    const input = get("message");
    const recent = new Map();
    let busy = false;
    let editing = null;

    function append(parent, tag, text = "", style = "") {
        const node = doc.createElement(tag);
        node.className = style;
        node.textContent = text;
        parent.append(node);
        return node;
    }

    function button(parent, label, handler) {
        const node = append(parent, "button", label);
        node.type = "button";
        node.addEventListener("click", handler);
        return node;
    }

    function message(mine, text) {
        const article = append(history, "article");
        const box = append(article, "div", mine ? "Y" : "D", mine ? "avatar me" : "avatar");
        box.setAttribute("aria-hidden", "true");
        const content = append(article, "div", "", "content");
        append(content, "strong", mine ? "You" : "Dottie");
        if (!mine) append(content, "small", "APP", "bot");
        append(content, "time", new Date().toLocaleTimeString([], {hour: "numeric", minute: "2-digit"}));
        const body = append(content, "div");
        append(body, "p", text);
        history.scrollTop = history.scrollHeight;
        return body;
    }

    function help() {
        const body = message(false, "Use these commands in #it-help.");
        for (const [cmd, args] of guide) {
            const line = append(body, "p");
            append(line, "code", cmd);
            append(line, "span", "  " + args);
        }
        history.scrollTop = history.scrollHeight;
    }

    function edit(ticketId = null, question = "") {
        if (busy) return;
        if (!get("key").value.trim()) {
            get("hint").textContent = "Enter your local API key first.";
            get("key").focus();
            return;
        }
        editing = ticketId;
        get("dialog-error").textContent = "";
        get("summary-label").hidden = !!ticketId;
        get("summary").disabled = !!ticketId;
        get("summary").value = question.slice(0, 90);
        get("detail").value = question;
        get("detail-name").textContent = ticketId ? "Why is this urgent?" : "Description";
        get("title").textContent = ticketId ? "Escalate ticket " + ticketId.slice(0, 8) : "New ticket";
        get("confirm").textContent = ticketId ? "Mark as urgent" : "Create ticket";
        get("editor").showModal();
    }

    function status(ticketId) {
        return deliver({action: "status", ticketId}, "/status " + ticketId);
    }

    function render(body, event, result) {
        const {kind, data} = result;
        if (kind === "answered" || kind === "abstained") {
            if (kind === "answered") {
                for (const step of data.steps) append(body, "p", step);
                for (const citation of data.citations) {
                    const source = append(body, "details");
                    append(source, "summary", "Source · " + citation.source_id + "#" + citation.chunk_index);
                    append(source, "p", citation.excerpt);
                }
            } else {
                append(body, "p", data.reason);
            }
            button(append(body, "div", "", "actions"), "Open a ticket", () => edit(null, event.question));
            return;
        }

        const titles = {created: "Ticket created", replayed: "Already received · no duplicate created",
            urgent: "Marked urgent", status: "Ticket status"};
        append(body, "strong", titles[kind]);
        const record = append(body, "div", "", "record");
        const summary = data.summary || event.summary;
        append(record, "p", summary);
        append(record, "code", data.id);
        if (data.status) append(record, "p", data.status + (data.is_urgent ? " · Urgent" : ""));
        if (data.is_urgent) {
            append(record, "p", data.urgency_reason);
            append(record, "small", "Escalated " + new Date(data.escalated_at).toLocaleString());
        }
        recent.set(data.id, summary);
        get("recent").replaceChildren();
        for (const [id, label] of [...recent].reverse()) {
            button(get("recent"), label, () => status(id)).title = id;
        }
        const actions = append(body, "div", "", "actions");
        button(actions, "Check status", () => status(data.id));
        if (!data.is_urgent && data.status !== "closed") {
            button(actions, "Mark as urgent", () => edit(data.id));
        }
        if (event.action === "create") {
            button(actions, "Replay event", () => deliver(event, "Replay ticket submission"));
        }
    }

    async function deliver(event, label) {
        if (busy) return;
        if (!get("key").value.trim()) {
            get("hint").textContent = "Enter your local API key first.";
            get("key").focus();
            return;
        }
        busy = true;
        get("send").disabled = true;
        get("hint").textContent = "Waiting for the triage API…";
        message(true, label);
        const body = message(false, "Working…");
        try {
            const result = await send(event);
            body.replaceChildren();
            render(body, event, result);
        } catch (error) {
            body.replaceChildren();
            append(body, "p", error instanceof TriageError ? error.message : "Could not complete this request.", "error");
            if (error.requestId) append(body, "small", "Request ID · " + error.requestId);
            if (error.retryable) {
                button(append(body, "div", "", "actions"), "Retry", () => deliver(event, "Retry last action"));
            }
        } finally {
            busy = false;
            get("send").disabled = false;
            get("hint").textContent = "Enter to send · Shift + Enter for a new line · Use synthetic data only";
            history.scrollTop = history.scrollHeight;
            input.focus();
        }
    }

    get("details").addEventListener("submit", e => {
        e.preventDefault();
        const summary = get("summary").value.trim();
        const detail = get("detail").value.trim();
        if ((!editing && !summary) || !detail || !get("key").value.trim()) {
            get("dialog-error").textContent = "Provide an API key and complete the required fields.";
            return;
        }
        get("editor").close();
        if (editing) {
            return deliver({action: "urgent", ticketId: editing, reason: detail}, "Mark urgent · " + detail);
        }
        return deliver({action: "create", eventId: crypto.randomUUID(), summary, description: detail},
            "Create ticket · " + summary);
    });
    get("cancel").addEventListener("click", () => get("editor").close());
    get("composer").addEventListener("submit", e => {
        e.preventDefault();
        const label = input.value.trim();
        if (!label || busy) return;
        try {
            const event = parseMessage(label, crypto.randomUUID());
            if (event.action === "help") {
                input.value = "";
                return help();
            }
            if (get("key").value.trim()) input.value = "";
            return deliver(event, label);
        } catch (error) {
            message(false, error.message);
        }
    });
    input.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            get("composer").requestSubmit();
        }
    });
    function draft(text) {
        input.value = text;
        input.focus();
    }
    get("lookup").addEventListener("click", () => draft("/status "));
    for (const node of doc.querySelectorAll("[data-new]")) node.addEventListener("click", () => edit());
    for (const node of doc.querySelectorAll("[data-help]")) node.addEventListener("click", help);
    for (const node of doc.querySelectorAll("[data-question]")) {
        node.addEventListener("click", () => draft(node.dataset.question));
    }
}

if (typeof document !== "undefined") bindChat(document);
