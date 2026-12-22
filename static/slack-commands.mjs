// Local simulation only. No Slack token, webhook, or delivery to another user.
import {TriageError} from "./triage.mjs";

export const guide = [
    ["/ask", "Ask an IT question, or just type your question."],
    ["/ticket", "Summary | Description"],
    ["/status", "Ticket ID"],
    ["/urgent", "Ticket ID | Reason"]
];

export function parseMessage(message, eventId) {
    const text = message.trim().replace(/^@dottie\b\s*/i, "");
    if (!text || /^\/help$/i.test(text)) return {action: "help"};
    if (!text.startsWith("/")) return {action: "ask", question: text};
    const [, command, args = ""] = text.match(/^(\S+)(?:\s+([\s\S]*))?$/);
    const split = args.indexOf("|");
    const left = split < 0 ? args.trim() : args.slice(0, split).trim();
    const right = split < 0 ? "" : args.slice(split + 1).trim();
    switch (command.toLowerCase()) {
        case "/ask":
            if (args) return {action: "ask", question: args};
            break;
        case "/ticket":
            if (left && right) return {action: "create", eventId, summary: left, description: right};
            break;
        case "/status":
            if (args) return {action: "status", ticketId: args.trim()};
            break;
        case "/urgent":
            if (left && right) return {action: "urgent", ticketId: left, reason: right};
            break;
    }
    throw new TriageError("Check the command format with /help.");
}
