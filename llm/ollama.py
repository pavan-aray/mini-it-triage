import json

from llm.config import CHAT_MODEL
from llm.prompt import build_messages
from ollama_client import post

SUPPORT_SCHEMA = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}},
    "required": ["supported"],
    "additionalProperties": False,
}


def chat(query: str, chunks: list[dict]) -> dict:
    """Ask whether the highest-ranked passage answers the question as written."""
    if not chunks:
        return {"status": "insufficient_evidence"}
    best = chunks[0]
    passage = best["text"]
    response = post(
        "/api/chat",
        {
            "model": CHAT_MODEL,
            "messages": build_messages(query, passage),
            "stream": False,
            "format": SUPPORT_SCHEMA,
            "options": {"temperature": 0, "num_predict": 32},
        },
        read_timeout=60,
    )
    try:
        result = json.loads(response["message"]["content"])
    except (ValueError, KeyError, TypeError):
        return {"status": "malformed_output"}

    if (
        not isinstance(result, dict)
        or set(result) != {"supported"}
        or type(result["supported"]) is not bool
    ):
        return {"status": "malformed_output"}
    if not result["supported"]:
        return {"status": "insufficient_evidence"}

    # Each passage contains at most two sentence groups. Preserve both the
    # instruction and its condition, even when these are separate sentences.
    return {
        "status": "answered",
        "steps": [f"{passage} [1]"],
        "citations": [
            {
                "source_id": best["source_id"],
                "chunk_index": best["chunk_index"],
                "excerpt": passage,
            }
        ],
    }
