from llm.config import MIN_SCORE
from llm.ollama import chat
from llm.prompt import build_messages
from llm.verify import verify_citations
from retrieval.pipeline import retrieve


def abstain(reason: str) -> dict:
    return {"status": "insufficient_evidence", "reason": reason}


def answer_from_chunks(query: str, chunks: list[dict], min_score: float) -> dict:
    """Apply the same gate and generation rules to live and evaluation requests."""
    if not chunks:
        return abstain("No knowledge sources were found.")
    if chunks[0]["score"] < min_score:
        return abstain("The closest source is below the retrieval threshold.")

    answer = chat(build_messages(query, chunks))
    if isinstance(answer, dict) and answer.get("status") == "insufficient_evidence":
        return abstain("The retrieved sources do not answer this question.")
    if not verify_citations(answer, chunks):
        return abstain("The answer could not be verified against the sources.")
    return answer


def ask(query: str, top_k: int = 3) -> dict:
    return answer_from_chunks(query, retrieve(query, top_k=top_k), MIN_SCORE)
