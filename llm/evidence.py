"""Decision policy for the small, curated IT knowledge base."""

from llm.config import MIN_LEAD, STRONG_SCORE


def score_lead(chunks: list[dict]) -> float | None:
    if len(chunks) < 2:
        return None
    return chunks[0]["score"] - chunks[1]["score"]


def confident_match(chunks: list[dict], minimum: float) -> bool:
    """Require the absolute floor and either high similarity or a clear lead."""
    if not chunks or chunks[0]["score"] < minimum:
        return False
    lead = score_lead(chunks)
    return chunks[0]["score"] >= STRONG_SCORE or (lead is not None and lead >= MIN_LEAD)


def quote_best(best: dict) -> dict:
    """Return the complete short passage with a source marker and exact citation."""
    return {
        "status": "answered",
        "steps": [f"{best['text']} [1]"],
        "citations": [
            {
                "source_id": best["source_id"],
                "chunk_index": best["chunk_index"],
                "excerpt": best["text"],
            }
        ],
    }
