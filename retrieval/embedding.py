import requests
from retrieval.config import OLLAMA_URL, MODEL


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Send a batch of strings to Ollama, get back one vector each."""
    resp = requests.post(
        OLLAMA_URL,
        json={"model": MODEL, "input": texts},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["embeddings"]


def embed_query(query: str) -> list[float]:
    """Embed a single user question."""
    return embed_texts([query])[0]   