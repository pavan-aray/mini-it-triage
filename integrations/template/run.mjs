// One JSON event per line in, one reply per line out. No external chat service.
import {createInterface} from "node:readline";
import {fromEnvironment} from "./adapter.mjs";

async function run() {
    const handle = fromEnvironment();
    const lines = createInterface({input:process.stdin, crlfDelay:Infinity});
    for await (const line of lines) {
        if (!line.trim()) continue;
        let event;
        try {
            event = JSON.parse(line);
        } catch {
            console.log(JSON.stringify({ok:false,kind:"error",message:"Invalid JSON."}));
            process.exitCode = 1;
            continue;
        }
        const result = await handle(event);
        console.log(JSON.stringify(result));
        if (!result.ok) process.exitCode = 1;
    }
}

run().catch(() => {
    console.error("Adapter failed. Check the trusted API URL and local configuration.");
    process.exitCode = 1;
});
