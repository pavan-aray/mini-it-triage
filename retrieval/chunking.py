from retrieval.config import CHUNK_SIZE


def split_sentences(text: str) -> list[str]:
    """Split on '. ' boundaries. Naive but fine for controlled articles."""
    sentences = text.split(". ")
    result = []
    for sentence in sentences:
        sentence = sentence.strip()
        if sentence:
            result.append(sentence)
    return result   

def chunk_text(text: str, chunk_size: int = CHUNK_SIZE) -> list[str]:
    """Return a list of chunks, each `chunk_size` sentences long."""
    sentences = split_sentences(text)
    chunks = []
    i = 0
    while i < len(sentences):
        chunk_sentences = sentences[i : i + chunk_size]
        chunk = " ".join(chunk_sentences)
        chunks.append(chunk)
        i += chunk_size
    return chunks    