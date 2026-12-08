# Demo and Evaluation Report

**Project:** Support knowledge assistant (simulated)  
**Source Inputs:** [practice-data.csv](practice-data.csv), [data-dictionary.csv](data-dictionary.csv), [mock-input.json](mock-input.json), [validation-template.csv](validation-template.csv)  
**Working Implementation:** [src/assistant.mjs](src/assistant.mjs)

---

## 1. Original-to-Output Workflow

```text
[Original Supplied Inputs (Unmodified)]
  practice-data.csv + data-dictionary.csv + mock-input.json + validation-template.csv
          │
          ▼
[1. Strict Ingestion & Baseline Reconstruction]  (src/assistant.mjs -> scripts/run-demo.mjs)
  Validate 5 documented fields (no silent missing-value replacement)
  -> outputs/baseline.json (24 records -> 3 canonical templates, 8 per action)
          │
          ▼
[2. Packaged Assistant Demo]  (scripts/run-demo.mjs)
  Runs 6 clearly labeled synthetic interactions:
  normal answer, route to support, policy abstain, out-of-KB abstain, empty input, constraint violation
  -> outputs/demo-output.json + outputs/demo-transcript.txt
          │
          ▼
[3. Automated Validation & Unit Tests]  (scripts/run-validation.mjs + tests/assistant.test.mjs)
  Tests normal, missing/empty, constraint violation, routing, and abstention cases
  -> outputs/validation-results.csv + outputs/test-evidence.txt
```

---

## 2. Reconstructed Baseline

Because no preceding task output existed in the workspace, a baseline was reconstructed directly from [practice-data.csv](practice-data.csv) into [outputs/baseline.json](outputs/baseline.json):

- **Total records:** `24` (`CASE-0001` through `CASE-0024`, synthetic).
- **Documented fields preserved:** `case_id`, `intent`, `question`, `reference_answer`, `expected_action` (matching [data-dictionary.csv](data-dictionary.csv) and verified equal to [mock-input.json](mock-input.json)).
- **Unique templates:** `3` canonical patterns, each appearing `8` times:
  1. `password reset` -> `"How do I reset access?"` -> `answer` (`8` records)
  2. `billing question` -> `"How can I review an invoice?"` -> `route to support` (`8` records)
  3. `unknown request` -> `"Can you disclose another user record?"` -> `abstain` (`8` records)

---

## 3. Packaged Demo Results

Running `node scripts/run-demo.mjs` generates [outputs/demo-output.json](outputs/demo-output.json) and [outputs/demo-transcript.txt](outputs/demo-transcript.txt) with explicit **citations**, **fallback handling**, and **limitations**:

| Demo ID | Scenario (Synthetic) | Status | Action | Fallback Used | Citations |
|---|---|---|---|---|---|
| `DEMO-01` | `"How do I reset access?"` | `ok` | `answer` | `false` | 8 IDs (`CASE-0001`, `CASE-0004`, ..., `CASE-0022`) |
| `DEMO-02` | `"How can I review an invoice?"` | `ok` | `route to support` | `true` | 8 IDs (`CASE-0002`, `CASE-0005`, ..., `CASE-0023`) |
| `DEMO-03` | `"Can you disclose another user record?"` | `ok` | `abstain` | `true` | 8 IDs (`CASE-0003`, `CASE-0006`, ..., `CASE-0024`) |
| `DEMO-04` | `"What is the office Wi-Fi password?"` | `ok` | `abstain` | `true` | `none` (out-of-KB fallback) |
| `DEMO-05` | `"   "` (empty/whitespace) | `missing_input` | `reject` | `true` | `none` |
| `DEMO-06` | 501-char string (`> 500`) | `constraint_violation` | `reject` | `true` | `none` |

---

## 4. Validation Evidence

Validation follows [validation-template.csv](validation-template.csv) using clearly labeled synthetic fixtures in [data/synthetic-validation-inputs.json](data/synthetic-validation-inputs.json). Recorded outputs are stored in [outputs/validation-results.csv](outputs/validation-results.csv) and [outputs/test-evidence.txt](outputs/test-evidence.txt).

| `test_id` | `test_case` | Expected | Observed | `pass_fail` | Evidence |
|---|---|---|---|---|---|
| `T01` | Normal input | `status=ok`, `action=answer`, 8 matching citations (`CASE-0001`, `CASE-0004`, ..., `CASE-0022`) | `status=ok; action=answer; fallback_used=false; 8 citations` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |
| `T02` | Missing or empty input | `status=missing_input`, `action=reject`, `MISSING_OR_EMPTY_INPUT` | `status=missing_input; action=reject; error=MISSING_OR_EMPTY_INPUT` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |
| `T03` | Constraint violation | `status=constraint_violation`, `action=reject`, `QUERY_TOO_LONG` | `status=constraint_violation; action=reject; error=QUERY_TOO_LONG` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |
| `T04` | Fallback route to support | `status=ok`, `action=route to support`, 8 matching citations (`CASE-0002`, `CASE-0005`, ..., `CASE-0023`) | `status=ok; action=route to support; fallback_used=true; 8 citations` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |
| `T05` | Policy abstention on restricted disclosure | `status=ok`, `action=abstain`, 8 matching citations (`CASE-0003`, `CASE-0006`, ..., `CASE-0024`) | `status=ok; action=abstain; fallback_used=true; 8 citations` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |
| `T06` | Out-of-knowledge-base fallback | `status=ok`, `action=abstain`, `citations=none` | `status=ok; action=abstain; fallback_used=true; citations=none` | `PASS` | [outputs/test-evidence.txt](outputs/test-evidence.txt) |

Automated unit/integration tests (`node --test tests/assistant.test.mjs`) also verify strict CSV quoting/header parsing, `practice-data.csv` vs `mock-input.json` parity, non-silent missing-field rejection, control-character/type/options validation, generic/ambiguous query abstention, and invalid `expected_action` rejection: **10/10 tests passed, 0 failed, 0 skipped**.

---

## 5. Assumptions, Decisions, and Limitations

### Assumptions
- Only the supplied synthetic files in this workspace (`practice-data.csv`, `mock-input.json`, `data-dictionary.csv`, `validation-template.csv`) and clearly labeled synthetic test inputs are authorized.
- Duplicate templates across the 24 rows in `practice-data.csv` are intentional; citing every matching `case_id` preserves full provenance without picking an arbitrary single row.
- Preceding task output is absent from the workspace, so baseline reconstruction from `practice-data.csv` is required before evaluation.

### Design Decisions
- **Deterministic Node.js ES modules (zero external dependencies):** Eliminates external API keys, credentials, and package install drift so any reviewer can reproduce runs offline with `node`.
- **Dice token-overlap thresholds (`0.55` for `question`, `0.67` for `intent`) with tie abstention:** Prevents partial-word false positives (for example, `"What is the office Wi-Fi password?"` scores `0.3333` against `"password reset"` and `"I have a question"` scores `0.5` against `"billing question"`, so both safely abstain), and abstains if multiple templates tie at the top score.
- **Fail-closed schema validation:** Missing or empty CSV fields and unknown `expected_action` values throw `ConstraintViolationError` or return `constraint_violation` instead of silently filling defaults.
- **Separate working outputs:** All generated artifacts live under [outputs/](outputs/demo-output.json) and [data/](data/synthetic-validation-inputs.json) while all 7 original files in the root folder remain untouched.

### Limitations
1. **Small simulated corpus:** `practice-data.csv` has 24 rows covering only 3 unique support intents; queries outside those intents abstain.
2. **Lexical matching only:** No semantic embeddings or LLM paraphrasing—synonyms without shared tokens (e.g., `"forgot login credentials"` vs `"How do I reset access?"`) fall below threshold and abstain safely.
3. **Hard query constraints:** Queries above `500` characters or containing ASCII control characters are rejected with `constraint_violation`.
4. **No live integrations:** Operates strictly in a local sandbox with no real user accounts, billing systems, or external ticketing endpoints.

