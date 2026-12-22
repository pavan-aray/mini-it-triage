"""Replay recorded cosine scores through the real answer policy, without inference."""

import hashlib
import json

from evaluation.evaluate import ROOT, metrics, read, reuse_reviews
from llm.config import MIN_LEAD, MIN_SCORE, STRONG_SCORE
from llm.pipeline import answer_from_chunks
from llm.verify import verify_citations
from retrieval.articles import ARTICLES
from retrieval.chunking import chunk_text

RUNS = ROOT / "runs"
SOURCE = RUNS / "ollama-2026-12-22.json"
REVIEWED = RUNS / "extractive-replay.json"


def passages():
    return {
        f"{name}#{i}": {"source_id": name, "chunk_index": i, "text": text}
        for name, article in ARTICLES.items()
        for i, text in enumerate(chunk_text(article["text"]))
    }


def replay(source):
    lookup = passages()
    rows = []
    for case in source["cases"]:
        chunks = [
            {**lookup[hit["chunk"]], "score": hit["score"]} for hit in case["top3"]
        ]
        trace = {}
        # The serving function receives no target, expected answer or grade.
        response = answer_from_chunks(
            case["question"], chunks, MIN_SCORE, trace, method="extractive"
        )
        row = {
            k: case[k]
            for k in ("id", "category", "question", "target", "expected", "top3")
        }
        if case["target"]:
            row["hit"] = any(r["chunk"] == case["target"] for r in case["top3"])
        row.update(
            decision=trace["decision"],
            response=response,
            score_lead=trace["score_lead"],
        )
        if response["status"] == "answered":
            row["valid_citations"] = verify_citations(response, chunks)
            row["review"] = None
        rows.append(row)
    return {
        "mode": "replay",
        "answer_method": "extractive",
        "source_started_utc": source["started_utc"],
        "source_index_sha256": source["index_sha256"],
        "passages_sha256": hashlib.sha256(
            json.dumps(lookup, sort_keys=True).encode()
        ).hexdigest(),
        "threshold": MIN_SCORE,
        "strong_score": STRONG_SCORE,
        "min_lead": MIN_LEAD,
        "cases": rows,
        "metrics": metrics(rows),
    }


def main():
    result = replay(json.loads(read(SOURCE)))
    reference = json.loads(read(REVIEWED))
    if result["passages_sha256"] != reference["passages_sha256"]:
        raise SystemExit(
            "Passages have changed. Collect fresh rankings before comparing."
        )
    for row in result["cases"]:
        print(row["id"], row["decision"])
    # This regression check can reuse prior grades only for exact matches.
    reuse_reviews(result, reference)
    print("Recorded rankings only. No inference or latency measurement.")
    print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()
