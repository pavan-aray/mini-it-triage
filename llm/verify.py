import re


def verify_citations(answer: dict, chunks: list[dict]) -> bool:
    """Require exact quotes and resolve step markers against the numbered prompt."""
    if not isinstance(answer, dict) or answer.get("status") != "answered":
        return False

    citations = answer.get("citations")
    steps = answer.get("steps")
    if not isinstance(citations, list) or not citations:
        return False
    if not isinstance(steps, list) or not steps:
        return False

    sources = {
        (chunk["source_id"], chunk["chunk_index"]): (str(i), chunk["text"])
        for i, chunk in enumerate(chunks, 1)
    }
    verified = set()
    for citation in citations:
        if not isinstance(citation, dict):
            return False
        source = citation.get("source_id")
        index = citation.get("chunk_index")
        excerpt = citation.get("excerpt")
        if not isinstance(source, str) or type(index) is not int:
            return False
        if not isinstance(excerpt, str) or not excerpt.strip():
            return False
        match = sources.get((source, index))
        if match is None or excerpt not in match[1]:
            return False
        verified.add(match[0])

    for step in steps:
        if not isinstance(step, str) or not step.strip():
            return False
        markers = set(re.findall(r"\[(\d+)\]", step))
        if not markers or not markers <= verified:
            return False
    return True
