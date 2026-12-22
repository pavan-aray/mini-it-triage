import json

from llm.config import CHAT_MODEL
from ollama_client import post


def chat(messages: list[dict]) -> dict:
    """An invalid generation cannot serve as evidence."""
    response = post(
        "/api/chat",
        {
            "model": CHAT_MODEL,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        },
        read_timeout=60,
    )
    try:
        return json.loads(response["message"]["content"])
    except (ValueError, KeyError, TypeError):
        return {}
