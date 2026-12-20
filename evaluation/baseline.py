"""A transparent offline comparison. No semantic embeddings or LLM are used."""

import re

from llm.pipeline import abstain
from retrieval.scoring import rank
from retrieval.store import load_index

STOP = set(
    """
a an and are as at be by can do does for from get how i if in is it my of on or
should that the them this to up what when where which who why will with
""".split()
)


def terms(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP


def retrieve(query):
    words = terms(query)
    return rank(
        [
            {**c, "score": len(words & terms(c["text"])) / max(len(words), 1)}
            for c in load_index()
        ],
        top_k=3,
    )


def answer(chunks, threshold):
    if not chunks or chunks[0]["score"] < threshold:
        return abstain("Low word coverage.")
    best = chunks[0]
    return {
        "status": "answered",
        "steps": [best["text"] + " [1]"],
        "citations": [
            {
                "source_id": best["source_id"],
                "chunk_index": best["chunk_index"],
                "excerpt": best["text"],
            }
        ],
    }
