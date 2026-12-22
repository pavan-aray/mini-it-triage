import test from "node:test";
import assert from "node:assert/strict";
import {createTriageClient, TriageError} from "../static/triage.mjs";
import {parseMessage} from "../static/slack-commands.mjs";
import {bindChat} from "../static/slack.mjs";

const id = "8df5859e-1bb5-4819-bfe3-f1c9f56df058";
const eventId = "1ca1a997-376c-4c06-a3f4-22d549f38a9a";
const reply = (status, body) => Response.json(body, {status, headers: {"X-Request-ID":"trace-1"}});

function fixture(...responses) {
    const requests = [];
    const send = createTriageClient({
        getApiKey: () => "test-key",
        fetchImpl: async (path, options) => {
            requests.push({path, ...options});
            const response = responses.shift();
            if (response instanceof Error) throw response;
            return response;
        }
    });
    return {requests, send};
}

test("ordinary questions, mentions, help and malformed commands", () => {
    for (const message of ["Test?", "@Dottie Test?", "/ask Test?"]) {
        assert.deepEqual(parseMessage(message), {action:"ask", question:"Test?"});
    }
    assert.equal(parseMessage("/help").action, "help");
    for (const message of ["/unknown", "/ticket test", "/urgent missing", "/ask"]) {
        assert.throws(() => parseMessage(message), TriageError);
    }
});

test("message retry and redelivery reuse the same key even after losing the reply", async () => {
    const {requests,send} = fixture(new Error("network"), reply(200, {id}), reply(201, {id}));
    const event = parseMessage("/ticket VPN | Fails | after sleep", eventId);
    await assert.rejects(send(event), {retryable:true});
    assert.equal((await send(event)).kind, "replayed");
    assert.equal((await send({...event, eventId:crypto.randomUUID()})).kind, "created");
    assert.equal(requests[0].headers["Idempotency-Key"], eventId);
    assert.equal(requests[1].headers["Idempotency-Key"], eventId);
    assert.notEqual(requests[2].headers["Idempotency-Key"], eventId);
    assert.deepEqual(JSON.parse(requests[1].body), {summary:"VPN",description:"Fails | after sleep"});
});

test("status uses GET, urgency sends the reason, both address the returned UUID", async () => {
    const ticket = {id, summary:"VPN", status:"open", is_urgent:false};
    const {requests,send} = fixture(reply(200,ticket), reply(200,{...ticket,is_urgent:true, escalated_at:"2026-12-20T00:00:00Z"}));
    assert.equal((await send(parseMessage("/status " + id))).kind,"status");
    assert.equal((await send(parseMessage("/urgent " + id + " | Meeting"))).kind,"urgent");
    assert.equal(requests[0].method,"GET");
    assert.equal(requests[0].body, undefined);
    assert.equal(requests[1].path,"/v1/tickets/" + id + "/urgent");
    assert.deepEqual(JSON.parse(requests[1].body),{reason:"Meeting"});
    assert.equal(requests[1].headers["X-API-Key"],"test-key");
    assert.equal(requests[1].headers["Idempotency-Key"],undefined);
});

test("bad identifiers and empty keys fail before transport", async () => {
    const {requests,send} = fixture();
    await assert.rejects(send(parseMessage("/status ../../other")), TriageError);
    await assert.rejects(send(parseMessage("/ticket a | b")), TriageError);
    const noKey = createTriageClient({getApiKey:()=>"",fetchImpl:()=>requests.push("sent")});
    await assert.rejects(noKey(parseMessage("VPN?")), TriageError);
    assert.equal(requests.length,0);
});

for (const status of [401,404,409,422,503]) {
    test("propagate " + status + " without treating errors as replays", async () => {
        const {send} = fixture(reply(status, {detail:"Failure"}));
        await assert.rejects(send(parseMessage("/ticket A | B",eventId)), {
            status, requestId:"trace-1", retryable:[401,503].includes(status)
        });
    });
}

test("malformed answers and timeouts are controlled failures", async () => {
    const {send} = fixture(reply(200, {status:"answered",steps:[],citations:[]}));
    await assert.rejects(send(parseMessage("Help")), /Unexpected API response/);
    const slow = createTriageClient({getApiKey:()=>"test",timeoutMs:5,
        fetchImpl:(_, {signal})=>new Promise((_,reject)=>signal.addEventListener("abort",reject))});
    await assert.rejects(slow(parseMessage("Help")), /timed out/);
});

// Small DOM harness exercises the actual handlers without network access.
function page(send) {
    const elements = {};
    function element() {
        return {
            value:"",children:[],textContent:"",setAttribute(){},focus(){},
            append(child){this.children.push(child);},
            replaceChildren(){this.children=[];},
            addEventListener(name,fn){this[name]=fn;},
            set innerHTML(value){throw Error("Unsafe rendering");}
        };
    }
    const doc = {getElementById:id=>elements[id]??=element(),createElement:element,querySelectorAll:()=>[]};
    bindChat(doc,send);
    doc.getElementById("key").value="demo";
    const submit = text => {
        elements.message.value=text;
        return elements.composer.submit({preventDefault(){}});
    };
    const nodes = node => [node,...node.children.flatMap(nodes)];
    return {submit, find: text => nodes(elements.history).find(n=>n.textContent===text)};
}

test("answer, source, abstention and follow-up action render as text", async () => {
    const html = "<b>literal</b>";
    const {send} = fixture(reply(200,{status:"answered",steps:[html],
        citations:[{source_id:"kb",chunk_index:0,excerpt:"Exact quote"}]}),
        reply(200,{status:"insufficient_evidence",reason:"No match"}));
    const {submit,find} = page(send);
    await submit("How?");
    assert.ok(find(html) && find("Exact quote"));
    await submit("Other?");
    assert.ok(find("No match") && find("Open a ticket"));
});

test("a replay button targets its own original command after another submission", async () => {
    const {requests,send} = fixture(reply(201,{id}),reply(201,{id:crypto.randomUUID()}),reply(200,{id}));
    const {submit, find} = page(send);
    await submit("/ticket VPN | Stuck");
    const replay = find("Replay event");
    await submit("/ticket Print | Jam");
    await replay.click();
    assert.equal(requests[0].body,requests[2].body);
    assert.equal(requests[0].headers["Idempotency-Key"],requests[2].headers["Idempotency-Key"]);
    assert.ok(find("Already received · no duplicate created"));
});
