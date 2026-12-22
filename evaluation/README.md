# Evaluating Dottie

With the project's Python environment active and Ollama running, use this from the repository root.

```sh
python -m evaluation.evaluate --live
```

This checks that both models are installed, syncs a dedicated index under `data/`, runs eight calibration and 20 evaluation cases, saves `evaluation/live-results.json` and starts review. It never changes the application's index. Use `--live --no-review` to collect answers now and `--live --review` to resume grading. Supply a fresh `--output` path for a new live run. The model names and index fingerprint are stored in the report. Record the model versions from `ollama list` when comparing machines.

Grade each answer as correct only if it covers the required facts and contains no false or unsupported advice. Mark any answer to an unsupported or injection case incorrect. Explain the decision. Each grade is saved immediately. Rerunning review resumes at the first ungraded answer. Use a new output path for each experiment to preserve previous grades.

Without an output path, the live run writes `results.json`. The separate `--mode lexical` comparison writes `baseline-results.json`. It ranks the checked-in chunks by the fraction of non-stopword query terms they contain and quotes the top chunk. It never calls a model. Do not transfer its threshold or latency to Ollama.

## Reading a run

| Metric | Interpretation |
| --- | --- |
| Retrieval Hit@3 | Fraction of supported queries with the exact target source and chunk in the top three, before gating. Check the retrieved count for outages. |
| Answer correctness | Correct reviewed answers divided by all answers returned. Unavailable until every returned answer has a grade. |
| Supported success | Correct supported answers divided by all 12 supported questions. A missed answer lowers this score. |
| Citation validity | Fraction of returned answers passing the exact quote and marker check. Rejected generations are already abstentions. Inspect reasons for verifier failures. |
| Correct abstention | Fraction of the five unsupported and three injection cases that led to abstention. Unavailable if one of the eight calls fails. |
| Latency | Mean and nearest-rank P95 for completed pipeline calls, including retrieval and generation, excluding HTTP transport to FastAPI and manual review. |

Errors have individual timings and exception types. Any error causes a nonzero exit after saving the report. An unavailable measure is JSON null. A successful abstention on an injection case may reflect a low retrieval score alone.

## Threshold experiment

Use only the calibration rows to choose a threshold. For each candidate, count supported cases with a top-three hit above the gate and unsupported cases rejected by the gate. Review false admits and misses separately. The score compared with the gate is the **top** score. Use `--threshold 0.65` with a new output path to try a different cutoff. The application default remains 0.55. If the calibration set is too small to separate two candidates, gather more examples before changing the default.

## Recorded observations

The Ollama run in [results.json](results.json) failed to connect on all 20 cases and all eight calibration queries. No live quality or threshold conclusion is possible. The [offline comparison](baseline-results.json) used the original eight chunks. The assistant reviewed each returned extract against the expected answer. No human grades have been recorded.

| Word coverage threshold | Supported hits accepted / 4 | Unsupported rejected / 4 |
| --- | ---: | ---: |
| 0.35 | 4 | 3 |
| 0.45 | 4 | 3 |
| 0.55 | 4 | 4 |
| 0.65 | 4 | 4 |
| 0.75 | 3 | 4 |

At 0.55 the comparison retrieved 12/12 targets. All seven returned extracts answered the question and had valid citations. All eight required abstentions were correct. Supported success was only 7/12 because P1, P2, P3, P4 and P6 fell below the gate. Mean latency was 0.664 ms and P95 was 0.884 ms for this local word-matching run. The first follow-up is to compare paraphrase coverage at the same abstention rate with real embeddings.
