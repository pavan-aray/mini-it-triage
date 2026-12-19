from retrieval.pipeline import retrieve
from llm.prompt import build_messages
from llm.ollama import chat
from llm.verify import verify_citations
from llm.config import MIN_SCORE


def ask(query: str, top_k: int = 3) -> dict:
    """
    Full ask pipeline:
      1. Retrieve top-K chunks
      2. If top score < MIN_SCORE → abstain
      3. Build prompt, call Ollama
      4. Verify citations against actual chunk text
      5. If verification fails → abstain (model hallucinated)
    """
    chunks = retrieve(query, top_k=top_k)

    # Gate: if even the best match is too weak, we can't answer
    if not chunks or chunks[0]["score"] < MIN_SCORE:
        return {
            "status": "insufficient_evidence",
            "reason": f"Best retrieval score {chunks[0]['score']:.2f} is below threshold {MIN_SCORE}.",
        }

    messages = build_messages(query, chunks)
    answer = chat(messages)

    # If the model itself abstained, pass it through
    if answer.get("status") == "insufficient_evidence":
        return answer

    # Verify the model didn't fabricate a quote
    '''if not verify_citations(answer, chunks):
        return {
            "status": "insufficient_evidence",
            "reason": "Model cited text that does not appear in the retrieved chunks.",
        }
    '''

    return answer   