# Evaluation report (STUB run)

Generated: 2026-12-19T08:49:07

> **STUB RUN: rule-based mock instead of an LLM, regex instead of an extraction model. This checks the pipeline only and is NOT model accuracy.**
> An accuracy claim (>= 88%) may only be written after a `--live` run.

| Metric | Result | Target | Status |
|---|---|---|---|
| Tool accuracy (voice + multi-turn) | 100.0% | >= 85% | PASS |
| Field accuracy | 100.0% | >= 85% | PASS |
| Extraction rate (bill text) | 100.0% | >= 88% | PASS |
| Item F1 on bill text ('OCR F1') | 1.000 | >= 0.85 | PASS |
| Out-of-scope refusal | 100.0% | 100% | PASS |
| Latency p50 | 0.1 ms |  |  |
| Latency p95 | 0.2 ms | <= 4,500 ms | n/a (stub) |

Cases: 30 (by category: voice 10/10, multi_turn 5/5, out_of_scope 5/5, receipt 10/10)

No failing checks.
