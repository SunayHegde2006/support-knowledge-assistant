# Grounded Response Evaluation Summary

## Metrics by Dataset Split

| Split | Total Cases | Correct | Correctness Rate | Action Match Rate | Mean Grounding Score |
|---|---:|---:|---:|---:|---:|
| Practice (`practice-data.csv`) | 24 | 24 | 100.0% | 100.0% | 1.00 |
| Held-out Synthetic (`data/held-out-questions.csv`) | 12 | 12 | 100.0% | 100.0% | 1.00 |
| Overall Combined | 36 | 36 | 100.0% | 100.0% | 1.00 |

## Unknown / Abstention Slice (Held-Out Synthetic)

- Unknown cases tested: 6
- Correctly abstained: 6/6

## Output Artifacts

- Full row-by-row evaluation table: `outputs/evaluation-table.csv`
- Baseline KB used: `data/baseline-kb.json` (canonical entries from `practice-data.csv` with curated keywords/guardrails)
