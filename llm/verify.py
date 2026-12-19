def verify_citations(answer: dict, chunks: list[dict]) -> bool:
    if answer.get("status") != "answered":
        return True

    chunk_lookup = {(c["source_id"], c["chunk_index"]): c["text"].lower() for c in chunks}

    for cit in answer.get("citations", []):
        key = (cit["source_id"], cit["chunk_index"])
        chunk_text = chunk_lookup.get(key)
        if chunk_text is None:
            return False

        excerpt = cit["excerpt"].lower()
        # Fast path: exact substring
        if excerpt in chunk_text:
            continue

        # Fallback: ≥80% of words appear in order
        words = excerpt.split()
        if len(words) < 3:
            return False  # too short to be meaningful
        found = 0
        pos = 0
        for w in words:
            idx = chunk_text.find(w, pos)
            if idx != -1:
                found += 1
                pos = idx + len(w)
        if found / len(words) < 0.8:
            return False

    return True   