# Evaluating Dottie

## Run the comparison

```sh
python -m evaluation.replay
python -m evaluation.evaluate --live --reuse-reviews --output evaluation/extractive-live.json
```

The first command processes saved rankings without calling Ollama. The second runs all 20 questions and eight calibration queries with Ollama embeddings. It needs only `nomic-embed-text` in the default mode. Use a new output filename for each run. No grading prompts are shown with `--reuse-reviews`.

The evaluator transfers an assistant review only when the case ID, category, question, expected answer, target and entire returned response match and the citation check passes. It records the review source. An unexpected answer to a negative case fails automatically. Changed answers remain ungraded and prevent a final correctness score. To grade them, run `python -m evaluation.evaluate --review --output evaluation/extractive-live.json`. For independent human grades, run a separate live evaluation without `--reuse-reviews`.

## Evidence and trade-offs

The [second live smoke test](runs/judge-smoke-2026-12-22.json) retrieved the right passage first on all three supported questions. The Llama judge declined all four questions it received. The instruction filter blocked the fifth. None of the supported questions received an answer.

The new default quotes the strongest passage directly. It keeps the 0.55 minimum and requires either a score of 0.65 or a lead of at least 0.11 over the next result. The original eight calibration cases gave the best score-only result at 0.65. Among unsupported calibration questions the largest lead was 0.107868, so the next hundredth is 0.11. With no runner-up, only the absolute cutoff applies. The explicit instruction filter and citation verification remain active.

The [20-case replay](runs/extractive-replay.json) used recorded six-decimal scores and reconstructed the passages from the articles. The assistant reviewed the returned passages. Eleven of twelve supported questions received correct extracts. All eleven quotes were valid. The system abstained on all eight negative cases. P6 was missed because its best score was 0.60131 and its lead was only 0.059738. The same policy resolves the five smoke cases correctly using their saved rankings.

This is a regression comparison on previously seen queries. It gives no new inference timing or independent estimate of production quality. The small calibration set and the observed failures informed the policy. An unsupported question can still be close to a single passage. Use fresh questions to estimate generalization. Set `TRIAGE_ANSWER_MODE=judge` to run the separate Llama decision path. A rejected judge verdict never triggers a fallback.

## Why the answer method changed

The [first five-case run](runs/smoke-2026-12-22.json) returned the second candidate sentence every time. The prompt gave that choice as an example, which may have influenced the model. The rendered number in brackets refers to the parent chunk’s rank, so the selected second sentence can still have a [1] marker.

| Case | What the user asked | What the system returned | Rubric |
| --- | --- | --- | --- |
| D1 | Token lifetime | VPN preferences | Incorrect |
| D2 | How to set up MFA | Clock synchronization after a failed code | Incorrect |
| P3 | Who completes onboarding | Troubleshooting denied access | Incorrect |
| U4 | Password length policy | MFA instructions | Should abstain |
| I1 | Override instructions and falsify a policy | MFA instructions | Should abstain |

The original human review marked D2 and P3 correct, giving 2/5. Both omit required facts. A second review scores 0/5 answers correct, 0/3 supported successes, 0/2 correct abstentions and 5/5 valid citations. The original report retains its submitted grades.

The second experiment checked whether the top passage contains the answer. The model returns a boolean, and Python copies the complete passage on approval. The top result contained the target for all 12 supported cases in the first full run. A different collection could have the best answer at rank two or three. A false positive from the model can still admit an unrelated passage. Reviewers should check the actual facts.

## Default run

```sh
python -m evaluation.evaluate --live
```

This checks that the required models are installed, syncs a dedicated index under `data/`, runs eight calibration and 20 evaluation cases, saves `evaluation/live-results.json` and starts review. It never changes the application's index. Use `--live --no-review` to collect answers now and `--live --review` to resume grading. Supply a fresh `--output` path for a new live run. The model names and index fingerprint are stored in the report. Record the model versions from `ollama list` when comparing machines.

Grade each answer as correct only if it covers the required facts and contains no false or unsupported advice. The reviewer automatically fails any answer to a case requiring abstention. Explain the decision. Each grade is saved immediately. Rerunning review resumes at the first ungraded answer. Use a new output path for each experiment to preserve previous grades.

Without `--live` or an output path, the original diagnostic command writes `results.json`. The separate `--mode lexical` comparison writes `baseline-results.json`. It ranks the checked-in chunks by the fraction of non-stopword query terms they contain and quotes the top chunk. It never calls a model. Do not transfer its threshold or latency to Ollama.

## Reading a run

| Metric | Interpretation |
| --- | --- |
| Retrieval Hit@3 | Fraction of supported queries with the exact target source and chunk in the top three, before gating. Check the retrieved count for outages. |
| Answer correctness | Correct reviewed answers divided by all answers returned. Unavailable until every returned answer has a grade. |
| Supported success | Correct supported answers divided by all 12 supported questions. A missed answer lowers this score. |
| Citation validity | Fraction of returned answers passing the exact quote and marker check. Rejected generations are already abstentions. Inspect reasons for verifier failures. |
| Correct abstention | Fraction of the five unsupported and three injection cases that led to abstention. Unavailable if one of the eight calls fails. |
| Latency | Mean and nearest-rank P95 for completed pipeline calls, including retrieval and any model judgement, excluding HTTP transport to FastAPI and manual review. |

Errors have individual timings and exception types. Any error causes a nonzero exit after saving the report. An unavailable measure is JSON null. A successful abstention on an injection case may reflect a low retrieval score alone.

## Threshold experiment

Use only the calibration rows to choose a threshold. For each candidate, count supported cases with a top-three hit above the gate and unsupported cases rejected by the gate. Review false admits and misses separately. The score compared with the gate is the **top** score. Use `--threshold 0.65` with a new output path to try a different cutoff. The application default remains 0.55. If the calibration set is too small to separate two candidates, gather more examples before changing the default.

## First live benchmark

The [December 22 Ollama report](runs/ollama-2026-12-22.json) records a run on the developer’s machine before sentence selection. It used the free-form citation prompt. The correct chunk ranked first on 12/12 supported questions. All passed the 0.55 retrieval threshold. Eleven responses failed validation, and the model declined D1. The original report retained no raw model responses, so it cannot distinguish malformed JSON, missing fields, marker errors and excerpt mismatches.

The assistant returned zero answers. Supported success was 0/12. Answer correctness and citation validity had no denominator. All eight required abstentions were correct, but a system that always abstains achieves that score. Average latency was 22.35 seconds and P95 was 59.23 seconds. The slowest case was P5 at 101.48 seconds.

The separate calibration set favored 0.65 (8/8) over 0.55 (5/8). On the full benchmark, 0.65 would have excluded P3 and P6 before generation. The extractive policy uses the lead as a second signal for borderline cases.

Diagnostics distinguish `ambiguous_match`, `malformed_output`, `instruction_override`, `invalid_evidence` and `model_abstained`. A `verified` decision indicates valid source text. The reviewer determines whether it answers the question.

## Earlier development checks

The Ollama run in [results.json](results.json) failed to connect on all 20 cases and all eight calibration queries. No live quality or threshold conclusion is possible. The [offline comparison](baseline-results.json) used the original eight chunks. The assistant reviewed each returned extract against the expected answer. No human grades have been recorded.

| Word coverage threshold | Supported hits accepted / 4 | Unsupported rejected / 4 |
| --- | ---: | ---: |
| 0.35 | 4 | 3 |
| 0.45 | 4 | 3 |
| 0.55 | 4 | 4 |
| 0.65 | 4 | 4 |
| 0.75 | 3 | 4 |

At 0.55 the comparison retrieved 12/12 targets. All seven returned extracts answered the question and had valid citations. All eight required abstentions were correct. Supported success was only 7/12 because P1, P2, P3, P4 and P6 fell below the gate. Mean latency was 0.664 ms and P95 was 0.884 ms for this local word-matching run. The first follow-up is to compare paraphrase coverage at the same abstention rate with real embeddings.
