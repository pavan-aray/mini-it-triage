const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const vm = require("node:vm");

function client(responses) {
    const calls = [];
    const elements = {};
    function element() {
        return {
            value: "example", children: [],
            addEventListener(_, callback) { this.click = callback; },
            replaceChildren() { this.children = []; },
            append(child) { this.children.push(child); },
            set innerHTML(_) { throw Error("HTML injection sink"); }
        };
    }
    const document = {
        getElementById(id) { return elements[id] ??= element(); },
        createElement: element
    };
    const fetch = async (path, request) => {
        calls.push({path, ...request});
        const [status, data] = responses.shift();
        return {status, ok: status < 300, json: async () => data};
    };
    vm.runInNewContext(readFileSync("static/app.js", "utf8"), {document, fetch, crypto});
    return {elements, calls};
}

for (const code of [401, 409, 500]) {
    test("HTTP " + code + " is an error", async () => {
        const {elements} = client([[code, {detail: "Failure"}]]);
        await elements.create.click();
        assert.equal(elements.ticket.textContent, code + " · Failure");
        assert.equal(elements.escalation.hidden, true);
    });
}

test("retry preserves key and escalation addresses the returned ticket", async () => {
    const {elements, calls} = client([
        [201, {id:"abc"}], [200, {id:"abc"}],
        [200, {is_urgent:true, escalated_at:"2026-01-01T00:00:00Z"}]
    ]);
    await elements.create.click();
    assert.match(elements.ticket.textContent, /Created/);
    await elements.retry.click();
    assert.match(elements.ticket.textContent, /Replayed/);
    assert.ok(calls[0].headers["Idempotency-Key"]);
    assert.equal(calls[0].headers["Idempotency-Key"], calls[1].headers["Idempotency-Key"]);
    elements.reason.value = "Meeting";
    await elements.urgent.click();
    assert.equal(calls[2].path, "/v1/tickets/abc/urgent");
    assert.deepEqual(JSON.parse(calls[2].body), {reason:"Meeting"});
    assert.match(elements.outcome.textContent, /Marked urgent/);
});

test("generated markup stays literal text", async () => {
    const text = "<b>Example</b>";
    const {elements} = client([[200, {status:"answered", steps:[text],
        citations:[{source_id:"vpn", chunk_index:0, excerpt:text}]}]]);
    await elements.ask.click();
    assert.equal(elements.answer.children[0].children[0].textContent, text);
    assert.ok(elements.answer.children[1].textContent.includes(text));
});
