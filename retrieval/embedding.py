import math

import requests

from ollama_client import post
from retrieval.config import MODEL


def valid_vector(vector):
    return (
        isinstance(vector, list)
        and any(vector)
        and all(type(x) in (float, int) and math.isfinite(x) for x in vector)
    )


def embed_texts(texts: list[str]) -> list[list[float]]:
    result = post("/api/embed", {"model": MODEL, "input": texts}, read_timeout=30)
    vectors = result.get("embeddings")
    if (
        not isinstance(vectors, list)
        or len(vectors) != len(texts)
        or not all(valid_vector(v) for v in vectors)
        or len({len(v) for v in vectors}) > 1
    ):
        raise requests.RequestException("Invalid embedding batch")
    return vectors


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]
