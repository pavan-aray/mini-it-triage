import math


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine of the angle between two vectors. -1 to +1."""
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(x * x for x in b))
    return dot / (mag_a * mag_b)


def score_chunks(query_vec: list[float], chunks: list[dict]) -> list[dict]:
    """Attach a 'score' field to every chunk."""
    return [{**c, "score": cosine_similarity(query_vec, c["embedding"])} for c in chunks]


def rank(scored: list[dict], top_k: int = 3) -> list[dict]:
    """Sort descending by score, keep the top K."""
    return sorted(scored, key=lambda c: c["score"], reverse=True)[:top_k]   