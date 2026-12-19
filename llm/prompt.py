def build_messages(query: str, chunks: list[dict]) -> list[dict]:
    """
    chunks: list of dicts with 'source_id', 'chunk_index', 'text', 'score'
    Returns: list of {role, content} messages for Ollama /api/chat
    """
    sources_block = "\n\n".join(
        f"[{i+1}] (source: {c['source_id']}#{c['chunk_index']})\n{c['text']}"
        for i, c in enumerate(chunks)
    )

    system = (
        "You are an IT support assistant. Answer ONLY using the numbered sources below. "
        "For every factual claim, include a citation in the format [n] where n is the source number. "
        "If the sources do not contain enough information to answer, respond with exactly: "
        '{"status": "insufficient_evidence", "reason": "<one sentence>"}'
        "Otherwise respond with: "
        '{"status": "answered", "steps": ["step 1 [n]", "step 2 [n]"], "citations": [{"source_id": "...", "chunk_index": n, "excerpt": "exact verbatim quote from that chunk"}]}'
    )   

    user = f"Sources:\n{sources_block}\n\nQuestion: {query}"

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]   