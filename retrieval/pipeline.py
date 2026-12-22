import hashlib

from retrieval.chunking import chunk_text
from retrieval.embedding import embed_query, embed_texts
from retrieval.scoring import rank, score_chunks
from retrieval.store import (
    IndexUnavailable,
    get_source_hashes,
    index_exists,
    load_index,
    save_index,
    valid_index,
)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def build_index(articles: dict[str, dict]) -> None:
    """Sync a complete article snapshot, including deletion-only changes."""
    exists = index_exists()
    previous = load_index() if exists else []
    hashes = get_source_hashes(previous)
    # Detect chunker changes even when the raw article hash is unchanged.
    old_texts = {}
    for chunk in previous:
        old_texts.setdefault(chunk["source_id"], []).append(chunk["text"])
    unchanged = {
        key
        for key, article in articles.items()
        if hashes.get(key) == content_hash(article["text"])
        and old_texts.get(key) == chunk_text(article["text"])
    }
    if exists and unchanged == set(articles) == set(hashes):
        return

    retained = [c for c in previous if c["source_id"] in unchanged]
    pending = []
    for key, article in articles.items():
        if key in unchanged:
            continue
        digest = content_hash(article["text"])
        for i, text in enumerate(chunk_text(article["text"])):
            pending.append(
                {
                    "source_id": key,
                    "chunk_index": i,
                    "text": text,
                    "content_hash": digest,
                }
            )

    if pending:
        vectors = embed_texts([c["text"] for c in pending])
        for chunk, vector in zip(pending, vectors, strict=True):
            chunk["embedding"] = vector
    if not valid_index(retained + pending):
        raise IndexUnavailable("Invalid embedding batch")
    save_index(retained + pending)


def retrieve(query: str, top_k: int = 3) -> list[dict]:
    index = load_index() if index_exists() else []
    if not index:
        return []
    vector = embed_query(query)
    if len(vector) != len(index[0]["embedding"]):
        raise IndexUnavailable("Incompatible embedding dimensions")
    return rank(score_chunks(vector, index), top_k)
