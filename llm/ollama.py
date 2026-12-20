import json

import requests

from llm.config import CHAT_MODEL, OLLAMA_URL


def chat(messages: list[dict]) -> dict:
    """An invalid generation cannot serve as evidence."""
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": CHAT_MODEL,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
        },
        timeout=(3, 120),
    )
    response.raise_for_status()
    try:
        return json.loads(response.json()["message"]["content"])
    except (ValueError, KeyError, TypeError):
        return {}
