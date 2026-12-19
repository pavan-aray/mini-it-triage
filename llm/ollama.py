import json
import requests
from llm.config import OLLAMA_URL, CHAT_MODEL


def chat(messages: list[dict]) -> dict:
    """Call Ollama chat, return parsed JSON from the model's reply."""
    resp = requests.post(
        OLLAMA_URL,
        json={"model": CHAT_MODEL, "messages": messages, "stream": False},
        timeout=120,
    )
    resp.raise_for_status()
    content = resp.json()["message"]["content"]

    # Model sometimes wraps JSON in markdown fences — strip them
    content = content.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1]
        content = content.rsplit("```", 1)[0]

    return json.loads(content)   