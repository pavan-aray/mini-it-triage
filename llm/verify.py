def verify_citations(answer: dict, chunks: list[dict]) -> bool:
    """
    Returns True only if every cited excerpt is a substring of the
    corresponding chunk's text (case-insensitive).
    """
    if answer.get("status") != "answered":
        return True  # abstentions have no citations to verify

    chunk_lookup = {(c["source_id"], c["chunk_index"]): c["text"] for c in chunks}

    for cit in answer.get("citations", []):
        key = (cit["source_id"], cit["chunk_index"])
        chunk_text = chunk_lookup.get(key)
        if chunk_text is None:
            return False
        if cit["excerpt"].lower() not in chunk_text.lower():
            return False
    return True   