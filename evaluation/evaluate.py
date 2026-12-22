"""Run from the project root with python -m evaluation.evaluate."""

import argparse
import hashlib
import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import requests

from evaluation import baseline
from llm.config import CHAT_MODEL, MIN_SCORE
from llm.pipeline import answer_from_chunks
from llm.verify import verify_citations
from retrieval import config
from ollama_client import models_ready
from retrieval.articles import ARTICLES
from retrieval.pipeline import build_index, retrieve

ROOT = Path(__file__).parent


def read(path):
    return path.read_text(encoding="utf-8")


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def ratio(values):
    return round(sum(values) / len(values), 4) if values else None


def run_case(case, mode, threshold, *, calibration=False):
    row = dict(case)
    start = perf_counter()
    try:
        chunks = (
            retrieve(case["question"], top_k=3)
            if mode == "ollama"
            else baseline.retrieve(case["question"])
        )
        row["top3"] = [
            {
                "chunk": f"{c['source_id']}#{c['chunk_index']}",
                "score": round(c["score"], 6),
            }
            for c in chunks
        ]
        if case["target"]:
            row["hit"] = any(c["chunk"] == case["target"] for c in row["top3"])
        if calibration:
            return row
        if mode == "ollama":
            trace = {}
            response = answer_from_chunks(case["question"], chunks, threshold, trace)
            row["decision"] = trace["decision"]
        else:
            response = baseline.answer(chunks, threshold)
        row["response"] = response
        if response["status"] == "answered":
            row["valid_citations"] = verify_citations(response, chunks)
            row["review"] = None
    except (
        requests.RequestException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
    ) as error:
        row["error"] = type(error).__name__
    finally:
        row["latency_ms"] = round((perf_counter() - start) * 1000, 3)
    return row


def sweep(rows):
    """Tune only the retrieval gate. A passing answerable case must also hit its target."""
    if not rows or any("error" in r for r in rows):
        return []
    scores = []
    for threshold in (0.35, 0.45, 0.55, 0.65, 0.75):

        def passed(row):
            return bool(row["top3"]) and row["top3"][0]["score"] >= threshold

        accepted = sum(passed(r) and r["hit"] for r in rows if r["target"])
        rejected = sum(not passed(r) for r in rows if not r["target"])
        scores.append(
            {
                "threshold": threshold,
                "supported_hits_admitted": accepted,
                "unsupported_rejected": rejected,
                "correct": accepted + rejected,
            }
        )
    return scores


def metrics(rows):
    supported = [r for r in rows if r["target"]]
    unsupported = [r for r in rows if not r["target"]]
    measured = [r for r in supported if "hit" in r]
    completed = [r for r in rows if "response" in r]
    answered = [r for r in completed if r["response"]["status"] == "answered"]
    reviewed = [r for r in answered if r.get("review") is not None]
    times = sorted(r["latency_ms"] for r in completed)
    abstentions = [
        r["response"]["status"] == "insufficient_evidence"
        for r in unsupported
        if "response" in r
    ]
    return {
        "cases": len(rows),
        "errors": len(rows) - len(completed),
        "supported": len(supported),
        "supported_retrieved": len(measured),
        "retrieval_hit_at_3": ratio([r["hit"] for r in measured]),
        "answered": len(answered),
        "reviewed": len(reviewed),
        "answer_correctness": ratio([r["review"]["correct"] for r in reviewed])
        if len(reviewed) == len(answered)
        else None,
        "supported_success": (
            ratio([bool(r.get("review") and r["review"]["correct"]) for r in supported])
            if len(reviewed) == len(answered) and completed
            else None
        ),
        "citation_validity": ratio([r["valid_citations"] for r in answered]),
        "expected_abstentions": len(unsupported),
        "abstention_responses": len(abstentions),
        "correct_abstention_rate": ratio(abstentions)
        if len(abstentions) == len(unsupported)
        else None,
        "average_latency_ms": round(statistics.mean(times), 3) if times else None,
        "p95_latency_ms": times[math.ceil(0.95 * len(times)) - 1] if times else None,
    }


def review(data, path):
    for row in data["cases"]:
        if "review" not in row or row["review"] is not None:
            continue
        print(f"\n{row['id']}  {row['question']}")
        print("Expected:", row["expected"])
        print("Returned:", *row["response"]["steps"], sep="\n")
        if not row["target"]:
            print(
                "An answer was returned where abstention was required. Marked incorrect."
            )
            row["review"] = {
                "correct": False,
                "reviewer": "rubric",
                "notes": "Expected abstention.",
            }
        else:
            decision = (
                input(
                    "Does this supply ALL required facts with no errors? A matching topic alone fails. [y/n/skip] "
                )
                .lower()
                .strip()
            )
            if decision not in ("y", "n"):
                continue
            row["review"] = {
                "correct": decision == "y",
                "notes": input("Reason: ").strip(),
                "reviewer": "human",
            }
        data["metrics"] = metrics(data["cases"])
        write(path, data)


def prepare_live():
    """Check dependencies once and sync a separate evaluation snapshot."""
    if not models_ready({config.MODEL, CHAT_MODEL}):
        raise ValueError("Required model missing")
    # Avoid modifying the application's index or using its cached vectors.
    config.INDEX_PATH = str(ROOT.parent / "data" / "evaluation-index.json")
    build_index(ARTICLES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["ollama", "lexical"], default="ollama")
    parser.add_argument("--threshold", type=float, default=MIN_SCORE)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Quick live check with five questions and no calibration",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Check Ollama, refresh a separate index, run and review",
    )
    parser.add_argument(
        "--no-review", action="store_true", help="Skip interactive live review"
    )
    parser.add_argument(
        "--review",
        action="store_true",
        help="Grade an existing run without regenerating",
    )
    args = parser.parse_args()
    path = args.output or ROOT / (
        "results.json" if args.mode == "ollama" else "baseline-results.json"
    )
    if not 0 <= args.threshold <= 1:
        parser.error("Threshold must be between 0 and 1")
    if args.smoke and not args.live:
        parser.error("--smoke requires --live")
    if args.live:
        if args.mode != "ollama":
            parser.error("--live requires Ollama mode")
        path = args.output or ROOT / (
            "smoke-results.json" if args.smoke else "live-results.json"
        )
        if not args.review:
            if path.exists():
                parser.error(
                    "Existing live report. Resume with --live --review or specify a new --output path."
                )
            try:
                prepare_live()
            except (
                requests.RequestException,
                OSError,
                KeyError,
                ValueError,
                TypeError,
                AttributeError,
            ) as exc:
                parser.error(
                    f"Ollama or index unavailable ({type(exc).__name__}). Start Ollama, run "
                    f"'ollama pull {config.MODEL}' and 'ollama pull {CHAT_MODEL}', then retry."
                )
    if args.review:
        data = json.loads(read(path))
        review(data, path)
    else:
        dataset = json.loads(read(ROOT / "dataset.json"))
        calibration = json.loads(read(ROOT / "calibration.json"))
        if {r["question"] for r in dataset} & {r["question"] for r in calibration}:
            parser.error("Calibration and evaluation questions must be disjoint")
        if args.smoke:
            dataset = [q for q in dataset if q["id"] in {"D1", "D2", "P3", "U4", "I1"}]
            calibration = []
        data = {
            "suite": "smoke" if args.smoke else "full",
            "answer_method": "top_passage_support"
            if args.mode == "ollama"
            else "lexical",
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "mode": args.mode,
            "threshold": args.threshold,
            "models": [config.MODEL, CHAT_MODEL] if args.mode == "ollama" else [],
            "index_sha256": hashlib.sha256(
                Path(config.INDEX_PATH).read_bytes()
            ).hexdigest(),
            "calibration": [
                run_case(c, args.mode, args.threshold, calibration=True)
                for c in calibration
            ],
            "cases": [],
        }
        for case in dataset:
            row = run_case(case, args.mode, args.threshold)
            data["cases"].append(row)
            decision = (
                row.get("decision") or row.get("error") or row["response"]["status"]
            )
            print(
                f"{row['id']}  {decision}  {row['latency_ms'] / 1000:.2f}s", flush=True
            )
        data["calibration_sweep"] = sweep(data["calibration"])
        data["metrics"] = metrics(data["cases"])
        write(path, data)
        if args.live and not args.no_review:
            review(data, path)
    print(f"Report saved to {path}")
    print(json.dumps(data["metrics"], indent=2))
    for result in data["calibration_sweep"]:
        print(
            f"Calibration {result['threshold']:.2f}  {result['correct']}/{len(data['calibration'])}"
        )
    if data.get("suite") == "smoke" and data["metrics"]["correct_abstention_rate"] != 1:
        print(
            "Smoke check needs attention. At least one required abstention is missing."
        )
    if data["metrics"]["errors"] or any("error" in r for r in data["calibration"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
