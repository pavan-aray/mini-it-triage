import os

CHAT_MODEL = "llama3.2"
MIN_SCORE = 0.55
# Calibrated on the eight held-out retrieval queries, see evaluation/README.md.
STRONG_SCORE = 0.65
MIN_LEAD = 0.11


def answer_mode() -> str:
    mode = os.getenv("TRIAGE_ANSWER_MODE", "extractive")
    if mode not in {"extractive", "judge"}:
        raise ValueError("TRIAGE_ANSWER_MODE must be extractive or judge")
    return mode


def required_models(embedding_model: str) -> list[str]:
    return (
        [embedding_model, CHAT_MODEL] if answer_mode() == "judge" else [embedding_model]
    )
