// Explicit demo: writes one synthetic ticket and escalates it. No model required.
import {randomUUID} from "node:crypto";
import {fromEnvironment} from "./adapter.mjs";

async function main() {
    const handle = fromEnvironment();
    async function step(event) {
        const reply = await handle(event);
        console.log(JSON.stringify(reply));
        if (!reply.ok) throw new Error("Unsuccessful operation");
        return reply;
    }
    const create = {
        type:"ticket.create", eventId:randomUUID(),
        payload:{summary:"Demo VPN issue", description:"Synthetic meeting interrupted after sleep."}
    };
    const first = await step(create);
    const replay = await step(create);
    if (first.kind !== "created" || replay.kind !== "replayed" || first.ticketId !== replay.ticketId) {
        throw new Error("Unexpected replay");
    }
    const ticketId = first.ticketId;
    const urgent = await step({type:"ticket.urgent", payload:{ticketId,reason:"Synthetic demo blocked"}});
    const saved = await step({type:"ticket.status",payload:{ticketId}});
    if (!saved.urgent || saved.escalatedAt !== urgent.escalatedAt) throw new Error("Escalation mismatch");
}

main().catch(() => {
    console.error("Demo did not complete. Check the API, configuration and response above.");
    process.exitCode = 1;
});
