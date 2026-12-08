# User Manual: Support Knowledge Assistant (Simulated)

This manual explains how to navigate the files in this repository, run the simulated support knowledge assistant, reproduce the demo and validation outputs, and inspect results.

---

## 1. Navigating the Project Folder

### Original Supplied Files (Reference Only — Do Not Modify)

| File | Purpose | Reference Role |
|---|---|---|
| [task-brief.pdf](task-brief.pdf) | Assignment brief, deliverables, acceptance criteria, and 100-point rubric | Defines required demo features (citations, fallback, limitations) and sandbox rules |
| [learning-guide.pdf](learning-guide.pdf) | Step-by-step practical walkthrough | Explains baseline reconstruction, non-silent missing values, and 3 required test types |
| [submission-checklist.pdf](submission-checklist.pdf) | Final verification & submission hygiene checklist | Used to verify reproducibility, file links, synthetic labeling, and zero PII/secrets |
| [practice-data.csv](practice-data.csv) | Supplied synthetic knowledge base (24 rows, 5 fields) | Primary input read by the assistant and baseline builder |
| [data-dictionary.csv](data-dictionary.csv) | Schema definition (`case_id`, `intent`, `question`, `reference_answer`, `expected_action`) | Authoritative column specification enforced by `src/assistant.mjs` |
| [mock-input.json](mock-input.json) | JSON copy of the 24 synthetic practice records | Verified for 1:1 parity against `practice-data.csv` in automated tests |
| [validation-template.csv](validation-template.csv) | Validation table template (`T01`–`T03` starter rows) | Column structure (`test_id,test_case,expected,observed,pass_fail,evidence`) used by `outputs/validation-results.csv` |

### Project Code, Tests, Fixtures & Outputs

| Path | Role |
|---|---|
| [src/assistant.mjs](src/assistant.mjs) | Core assistant library and CLI (`parseCsv`, `validateKnowledgeBase`, `loadKnowledgeBase`, `buildBaseline`, `answerQuery`) |
| [scripts/run-demo.mjs](scripts/run-demo.mjs) | Reconstructs `outputs/baseline.json` and runs the 6-case packaged demo |
| [scripts/run-validation.mjs](scripts/run-validation.mjs) | Runs synthetic validation cases (`T01`–`T06`) and writes CSV + text evidence |
| [scripts/verify-docs.mjs](scripts/verify-docs.mjs) | Checks that documentation links, references, and reported counts match actual files |
| [scripts/verify-repo.mjs](scripts/verify-repo.mjs) | Verifies git status, unmodified original files, and submission hygiene (no secrets/PII) |
| [tests/assistant.test.mjs](tests/assistant.test.mjs) | Automated `node:test` unit and integration suite (10 tests) |
| [data/synthetic-validation-inputs.json](data/synthetic-validation-inputs.json) | Clearly labeled synthetic validation inputs for `T01`–`T06` |
| [outputs/baseline.json](outputs/baseline.json) | Reconstructed baseline summary (24 records, 3 templates, action counts) |
| [outputs/demo-output.json](outputs/demo-output.json) | Structured JSON output of the 6-interaction packaged demo |
| [outputs/demo-transcript.txt](outputs/demo-transcript.txt) | Human-readable transcript of the packaged demo |
| [outputs/validation-results.csv](outputs/validation-results.csv) | Completed validation table preserving `validation-template.csv` columns |
| [outputs/test-evidence.txt](outputs/test-evidence.txt) | Detailed expected vs observed test log referenced by `validation-results.csv` |
| [README.md](README.md) | Repository overview and quick-start entry point |
| [REPORT.md](REPORT.md) | Demo and evaluation report with workflow, decisions, and limitations |

---

## 2. Prerequisites

- **Node.js** (tested with `v26.14.0`; uses only built-in `node:fs`, `node:path`, `node:url`, `node:test`, `node:assert/strict` — no `npm install` needed).
- **Git** (optional, for repository inspection; tested with `2.51.1`). On Windows, if your shell reports `detected dubious ownership`, run `git config --global --add safe.directory "<repo-path>"` (using forward slashes) or pass `git -c safe.directory="<repo-path>" status`.

Run all commands from the repository root (`Task4/`).

---

## 3. How to Use the Assistant

### A. Ask a Single Question (CLI)

Human-readable output:
```bash
node src/assistant.mjs --query "How do I reset access?"
```

Structured JSON output (recommended for automation or inspection):
```bash
node src/assistant.mjs --query "How do I reset access?" --json
```

Reconstruct and print the baseline JSON to stdout:
```bash
node src/assistant.mjs --baseline
```

Use a custom CSV knowledge base file (must match [data-dictionary.csv](data-dictionary.csv) fields):
```bash
node src/assistant.mjs --kb practice-data.csv --query "How can I review an invoice?" --json
```

### B. Run the Full Packaged Demo

```bash
node scripts/run-demo.mjs
```
This reads [practice-data.csv](practice-data.csv), regenerates [outputs/baseline.json](outputs/baseline.json), runs 6 clearly labeled synthetic scenarios (`DEMO-01` through `DEMO-06`), and writes [outputs/demo-output.json](outputs/demo-output.json) and [outputs/demo-transcript.txt](outputs/demo-transcript.txt).

### C. Run Tests and Validation

Run the unit & integration test suite:
```bash
node --test tests/assistant.test.mjs
```

Regenerate validation evidence (`outputs/validation-results.csv` and `outputs/test-evidence.txt`):
```bash
node scripts/run-validation.mjs
```

Run repository and documentation checks:
```bash
node scripts/verify-docs.mjs
node scripts/verify-repo.mjs
```

---

## 4. Understanding Output Fields & Constraints

Every call to `answerQuery` (or `--query --json`) returns:

- **`status`**: `"ok"`, `"missing_input"`, or `"constraint_violation"`.
- **`action`**: `"answer"`, `"route to support"`, `"abstain"`, or `"reject"`.
- **`answer`**: Grounded response text with inline citation or fallback tag.
- **`citations`**: Array of matching `case_id` values from [practice-data.csv](practice-data.csv) (empty `[]` when abstaining out-of-KB or rejecting invalid input).
- **`matched_intent`**: Matched `intent` string or `null`.
- **`confidence`**: Match score from `0` to `1` (`1` = exact normalized match; default thresholds: `0.55` for `question`, `0.67` for `intent`).
- **`fallback_used`**: `true` when routing to support, abstaining, or rejecting input; `false` only for direct grounded answers.
- **`limitations`**: Explicit runtime limitations attached to every response.
- **`error`**: `null` on `status: "ok"`, or `{ code, message }` when rejected (`MISSING_OR_EMPTY_INPUT`, `QUERY_TOO_LONG`, `DISALLOWED_CONTROL_CHARS`, `INVALID_INPUT_TYPE`, `INVALID_QUESTION_TYPE`, `INVALID_OPTIONS`, `INVALID_KNOWLEDGE_BASE`).

### Input & Schema Constraints
1. Queries must be non-empty strings (`<= 500` characters, no ASCII control characters).
2. Knowledge-base CSV files must contain all 5 fields from [data-dictionary.csv](data-dictionary.csv) with no blank values and only allowed actions (`answer`, `route to support`, `abstain`). Missing values trigger an explicit error rather than silent substitution.

