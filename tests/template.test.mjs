import assert from "node:assert/strict";
import test from "node:test";
import {createAdapter, creationKey, fromEnvironment, normalize} from "../integrations/template/adapter.mjs";
import {createTriageClient} from "../static/triage.mjs";

const id = "7f1290b3-32fb-4b46-8280-273ccd479c5a";
const create = {type:"ticket.create", eventId:"vendor-314", payload:{summary:"VPN",description:"Test"}};

test("derivation is stable across independent adapters and isolated by channel namespace", () => {
    const key = creationKey("chat/team-a", "vendor-314");
    assert.match(key,/^[a-f0-9]{8}-[a-f0-9]{4}-8[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
    assert.equal(key,normalize(create,"chat/team-a").eventId);
    assert.notEqual(key,creationKey("chat/team-b","vendor-314"));
    assert.notEqual(key,creationKey("chat/team-a","vendor-315"));
    assert.notEqual(creationKey("a:b","c"),creationKey("a","b:c"));
    const changed = {...create, payload:{summary:"different", description:"new"}};
    assert.equal(key,normalize(changed,"chat/team-a").eventId);
});

test("ticket events use the common transport and never forward channel metadata", async () => {
    const requests = [];
    const responses = [[201,{id}], [200,{id}], [409,{detail:"Conflict"}]];
    const send = createTriageClient({
        getApiKey:()=>"private-key", baseUrl:"https://trusted.example/",
        fetchImpl:async(path, options)=>{
            requests.push({path, ...options});
            const [status, data] = responses.shift();
            return Response.json(data, {status,headers:{"X-Request-ID":"trace-4"}});
        }
    });
    const deliver = event=>createAdapter({namespace:"channel-a",send})({...event, url:"https://bad.example", extra:"secret ticket text"});
    const first = await deliver(create);
    assert.deepEqual(first,{ok:true,kind:"created",ticketId:id,requestId:"trace-4"});
    assert.equal((await deliver(create)).kind,"replayed");
    const conflict = await deliver({...create, payload:{...create.payload, summary:"changed"}});
    assert.equal(conflict.status,409);
    assert.equal(conflict.retryable,false);
    assert.equal(conflict.requestId,"trace-4");
    assert.equal(new Set(requests.map(r=>r.headers["Idempotency-Key"])).size,1);
    assert.equal(requests[0].path,"https://trusted.example/v1/tickets");
    assert.equal(requests[0].redirect,"error");
    assert.deepEqual(JSON.parse(requests[0].body),create.payload);
    assert.ok(!JSON.stringify(first).includes("private-key"));
});

test("unsolicited bot messages, unknown actions and missing upstream IDs cannot create tickets", async () => {
    let calls = 0;
    const adapter = createAdapter({namespace:"chat",send:async()=>{calls++;}});
    assert.equal((await adapter({...create,bot:true})).kind,"ignored");
    assert.equal((await adapter({type:"ticket.create",payload:create.payload})).ok,false);
    assert.equal((await adapter({type:"unknown"})).ok,false);
    assert.equal(calls,0);
});

test("unsupported questions retain the abstention, and supported ones keep citations", async () => {
    const replies = [
        {kind:"abstained",data:{reason:"No match"}},
        {kind:"answered",data:{steps:["Step [1]"],citations:[{source_id:"kb",chunk_index:1,excerpt:"Step"}]}}
    ];
    const handle = createAdapter({namespace:"test",send:async command=>{
        assert.deepEqual(command,{action:"ask",question:"Help?"});
        return replies.shift();
    }});
    const question = {type:"question",payload:{text:"Help?"}};
    assert.equal((await handle(question)).text,"No match");
    const result = await handle(question);
    assert.equal(result.text,"Step [1]");
    assert.equal(result.sources[0].excerpt,"Step");
});

test("ticket actions expose status and timestamp but omit description and reason", async () => {
    const handle = createAdapter({namespace:"demo", send:async command=>{
        assert.equal(command.ticketId,id);
        return {kind:command.action, data:{
            id,status:"open",is_urgent:true,escalated_at:"2026-12-23T10:00:00Z",
            description:"private",urgency_reason:"private"
        }};
    }});
    for (const type of ["ticket.status","ticket.urgent"]) {
        const result=await handle({type,payload:{ticketId:id,reason:"private"}});
        assert.ok(result.urgent && result.escalatedAt);
        assert.ok(!JSON.stringify(result).includes("private"));
    }
});

test("reject insecure remote base URLs and block delivery without credentials", async () => {
    for (const url of ["http://insecure.example","file:///tmp/example","https://user:pass@example.org","bad"]) {
        assert.throws(()=>fromEnvironment({TRIAGE_BASE_URL:url}));
    }
    const result = await fromEnvironment({})(create);
    assert.equal(result.ok,false);
    assert.match(result.message,/API key/);
});
