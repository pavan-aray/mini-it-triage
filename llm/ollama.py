import json

from llm.config import CHAT_MODEL
from llm.prompt import build_messages, evidence_options
from ollama_client import post

MAX_SENTENCES = 3


def selection_schema(count: int) -> dict:
    return {
        "type": "object",
        "properties": {
            "ids": {
                "type": "array",
                "items": {"type": "integer", "enum": list(range(1, count + 1))},
                "maxItems": MAX_SENTENCES,
            }
        },
        "required": ["ids"],
        "additionalProperties": False,
    }


def chat(query: str, chunks: list[dict]) -> dict:
    """Ollama selects evidence. Only the server can supply text and citations."""
    options = evidence_options(chunks)
    if not options:
        return {"status": "insufficient_evidence"}
    response = post(
        "/api/chat",
        {
            "model": CHAT_MODEL,
            "messages": build_messages(query, options),
            "stream": False,
            "format": selection_schema(len(options)),
            "options": {"temperature": 0, "num_predict": 48},
        },
        read_timeout=60,
    )
    try:
        result = json.loads(response["message"]["content"])
    except (ValueError, KeyError, TypeError):
        return {"status": "malformed_output"}

    if not isinstance(result, dict) or set(result) != {"ids"}:
        return {"status": "malformed_output"}
    ids = result["ids"]
    if (
        not isinstance(ids, list)
        or len(ids) > MAX_SENTENCES
        or any(type(i) is not int or not 1 <= i <= len(options) for i in ids)
        or len(set(ids)) != len(ids)
    ):
        return {"status": "invalid_selection"}
    if not ids:
        return {"status": "insufficient_evidence"}

    steps, citations = [], []
    for i in ids:
        rank, excerpt = options[i - 1]
        chunk = chunks[rank - 1]
        steps.append(f"{excerpt} [{rank}]")
        citations.append(
            {
                "source_id": chunk["source_id"],
                "chunk_index": chunk["chunk_index"],
                "excerpt": excerpt,
            }
        )
    return {"status": "answered", "steps": steps, "citations": citations}
