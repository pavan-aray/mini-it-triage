import hashlib

from retrieval.chunking import chunk_text
from retrieval.embedding import embed_texts, embed_query
from retrieval.store import save_index, load_index, index_exists, get_source_hashes
from retrieval.scoring import score_chunks, rank


def content_hash(text: str) -> str:
    """SHA-256 of the article text. Changes when the text changes."""
    return hashlib.sha256(text.encode()).hexdigest()


def build_index(articles: dict[str, dict]) -> None:
    """Index only the articles that have changed since last run."""

    # 1. Load old index
    if index_exists():
        old_index = load_index()
    else:
        old_index = []

    old_hashes = get_source_hashes(old_index)

    # 2. Find which articles changed
    changed = {}
    for source_id, article in articles.items():
        h = content_hash(article["text"])
        if h != old_hashes.get(source_id):
            changed[source_id] = article

    if not changed:
        print("No changes detected. Skipping embed.")
        return

    # 3. Chunk and collect metadata for changed articles
    texts = []
    meta = []
    for source_id, article in changed.items():
        h = content_hash(article["text"])
        chunks = chunk_text(article["text"])
        for i, chunk in enumerate(chunks):
            texts.append(chunk)
            meta.append({
                "source_id": source_id,
                "chunk_index": i,
                "text": chunk,
                "content_hash": h,
            })

    # 4. Embed all new chunks in one batch
    vectors = embed_texts(texts)

    # 5. Pair each chunk's metadata with its vector
    new_chunks = []
    for m, v in zip(meta, vectors):
        chunk = dict(m)
        chunk["embedding"] = v
        new_chunks.append(chunk)

    # 6. Merge unchanged + new, save
    unchanged = []
    for c in old_index:
        if c["source_id"] not in changed:
            unchanged.append(c)

    save_index(unchanged + new_chunks)
    print(f"Indexed {len(new_chunks)} new chunks from {len(changed)} source(s).")


def retrieve(query: str, top_k: int = 3) -> list[dict]:
    """Find the top_k most similar chunks for a user question."""
    """
    Query pipeline:
      1. Load index from disk
      2. Embed the query (one Ollama call)
      3. Score every chunk against the query vector
      4. Return top-K by cosine similarity
    """
    index = load_index()
    q_vec = embed_query(query)
    scored = score_chunks(q_vec, index)
    return rank(scored, top_k)   