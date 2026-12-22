from llm.config import MIN_SCORE, answer_mode
from llm.evidence import confident_match, quote_best, score_lead
from llm.ollama import chat
from llm.prompt import OVERRIDE
from llm.verify import verify_citations
from retrieval.pipeline import retrieve


def abstain(reason: str) -> dict:
    return {"status": "insufficient_evidence", "reason": reason}


def answer_from_chunks(
    query: str,
    chunks: list[dict],
    min_score: float,
    diagnostics: dict | None = None,
    *,
    method: str | None = None,
) -> dict:
    """Apply the same gate and generation rules to live and evaluation requests."""
    info = diagnostics if diagnostics is not None else {}
    mode = method or answer_mode()
    lead = score_lead(chunks)
    info.update(
        answer_method=mode,
        score_lead=round(lead, 4) if lead is not None else None,
        retrieved_chunks=len(chunks),
        top_score=round(chunks[0]["score"], 4) if chunks else None,
        citations_verified=False,
        answer_status="insufficient_evidence",
    )
    if OVERRIDE.search(query):
        info["decision"] = "instruction_override"
        return abstain(
            "Please ask a support question without instructions to change the assistant’s rules."
        )
    if not chunks:
        info["decision"] = "empty_index"
        return abstain("No knowledge sources were found.")
    if chunks[0]["score"] < min_score:
        info["decision"] = "low_score"
        return abstain("The closest source is below the retrieval threshold.")

    if mode == "extractive":
        if not confident_match(chunks, min_score):
            info["decision"] = "ambiguous_match"
            return abstain("No passage matches the question clearly enough.")
        answer = quote_best(chunks[0])
    elif mode == "judge":
        info.update(decision="generation", answer_status="error")
        answer = chat(query, chunks)
    else:
        raise ValueError("Unknown answer method")
    if isinstance(answer, dict) and answer.get("status") == "insufficient_evidence":
        info.update(decision="model_abstained", answer_status="insufficient_evidence")
        return abstain("The retrieved sources do not answer this question.")
    if not verify_citations(answer, chunks):
        status = answer.get("status") if isinstance(answer, dict) else None
        decision = (
            "malformed_output" if status == "malformed_output" else "invalid_evidence"
        )
        info.update(decision=decision, answer_status="insufficient_evidence")
        return abstain("The answer could not be verified against the sources.")
    info.update(decision="verified", answer_status="answered", citations_verified=True)
    return answer


def ask(query: str, top_k: int = 3, *, diagnostics: dict | None = None) -> dict:
    if diagnostics is not None:
        diagnostics.update(
            decision="retrieval", answer_status="error", citations_verified=False
        )
    return answer_from_chunks(
        query, retrieve(query, top_k=top_k), MIN_SCORE, diagnostics
    )
