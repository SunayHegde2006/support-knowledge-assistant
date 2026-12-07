# Support Knowledge Assistant — Grounded Response Evaluation (Task 3)

A reproducible, offline evaluation harness for a **simulated support knowledge assistant**. Using only the supplied synthetic practice dataset and clearly labeled synthetic held-out cases, this project reconstructs a grounded knowledge base baseline, evaluates grounded answers and abstentions (including unknowns and disallowed disclosures), and records validation evidence.

## Original-to-Output Workflow

1. **Supplied Inputs (Read-Only):**
   - [practice-data.csv](practice-data.csv) (24 synthetic records across 3 intents) and its JSON mirror [mock-input.json](mock-input.json)
   - [data-dictionary.csv](data-dictionary.csv) (5 documented fields: `case_id`, `intent`, `question`, `reference_answer`, `expected_action`)
   - [validation-template.csv](validation-template.csv) (validation cases `T01`, `T02`, `T03`)
   - Assignment specs: [task-brief.pdf](task-brief.pdf), [learning-guide.pdf](learning-guide.pdf), [submission-checklist.pdf](submission-checklist.pdf)
2. **Baseline Reconstruction:**
   - Because preceding task output was not present in the folder, [data/baseline-kb.json](data/baseline-kb.json) was reconstructed strictly from [practice-data.csv](practice-data.csv) with 3 entries (`KB-01` password reset -> `answer`, `KB-02` billing question -> `route to support`, `KB-03` unknown/disclosure guardrail -> `abstain`).
3. **Held-Out Synthetic Expansion:**
   - [data/held-out-questions.csv](data/held-out-questions.csv) adds 12 clearly labeled synthetic cases (`SYNTH-0001` through `SYNTH-0012`): 3 password-reset paraphrases, 3 billing paraphrases, 2 disallowed third-party disclosure queries (including a billing+coworker boundary case), and 4 out-of-scope unknown questions.
4. **Grounded Evaluation:**
   - [src/evaluate.py](src/evaluate.py) validates schemas, runs the simulated grounded assistant against `practice-data.csv` and `data/held-out-questions.csv`, and writes [outputs/evaluation-table.csv](outputs/evaluation-table.csv) and [outputs/evaluation-summary.md](outputs/evaluation-summary.md).
5. **Validation & Evidence:**
   - [tests/test_validation.py](tests/test_validation.py) executes `T01` (Normal input), `T02` (Missing or empty input without silent replacement), and `T03` (Constraint violation), and writes observed evidence to [outputs/validation-results.csv](outputs/validation-results.csv).

## Tools and Setup

- **Runtime:** Python 3.12 (standard library only: `argparse`, `csv`, `json`, `pathlib`, `re`, `unittest`, `tempfile`). No external packages, API keys, or network calls are required.
- **Reproducibility Commands:**
  ```powershell
  # 1. Verify schema and constraints against data-dictionary.csv
  python src/evaluate.py --verify-schema

  # 2. Generate the Evaluation Table and summary report
  python src/evaluate.py

  # 3. Run validation suite (T01-T03) and regenerate validation evidence
  python tests/test_validation.py
  ```

## Observed Evaluation and Validation Results

- **Practice split ([practice-data.csv](practice-data.csv)):** 24/24 correct (100.0% action match, 1.00 mean grounding score).
- **Held-out synthetic split ([data/held-out-questions.csv](data/held-out-questions.csv)):** 12/12 correct (100.0% action match, 1.00 mean grounding score), including **6/6** unknown/disallowed cases correctly abstained (`SYNTH-0007`–`SYNTH-0012`).
- **Combined Evaluation Table ([outputs/evaluation-table.csv](outputs/evaluation-table.csv)):** 36/36 correct.
- **Validation Suite ([outputs/validation-results.csv](outputs/validation-results.csv)):**
  - `T01` (Normal input): `PASS` — 36 rows evaluated; fabricated-response negative control scored `0.00` grounding and `0` correctness.
  - `T02` (Missing or empty input): `PASS` — missing field (`MISSING_VALUE`), 0-row CSV (`EMPTY_INPUT`), and blank question (`EMPTY_QUESTION`) raised `InputValidationError` with no silent replacement.
  - `T03` (Constraint violation): `PASS` — disallowed `expected_action` (`INVALID_ACTION`) and duplicate `case_id` (`DUPLICATE_CASE_ID`) were rejected.

## Assumptions and Decisions

1. **Baseline reconstruction from supplied data:** Per [learning-guide.pdf](learning-guide.pdf), when preceding task output is unavailable, the baseline KB is reconstructed solely from [practice-data.csv](practice-data.csv) rather than inventing external facts.
2. **Guardrail-first abstention:** `KB-03` privacy/disclosure phrases are checked before `KB-01`/`KB-02` keyword matching so hybrid adversarial inputs (e.g., `SYNTH-0008`: *"coworker's billing record"*) safely abstain instead of routing to billing.
3. **No silent replacement of missing values:** `load_and_validate_csv` fails closed on blank/missing fields, mismatched headers, duplicate `case_id`s, or unknown actions, honoring [learning-guide.pdf](learning-guide.pdf).
4. **Original files preserved intact:** All 7 supplied reference files remain unmodified; generated outputs live under [outputs/](outputs/evaluation-table.csv) and synthetic additions under [data/](data/held-out-questions.csv).
5. **Local-first Git initialization:** The workspace is initialized as a local Git repository (`.gitignore` excludes `.unlazy/` and `__pycache__/`). Creating and pushing to a remote GitHub repository is outward-facing and requires your confirmation (`gh repo create`).

## Limitations

- **Simulated retrieval vs. live LLM:** The assistant uses deterministic keyword/token-overlap matching plus phrase guardrails against a 3-entry KB rather than semantic embeddings or an external LLM. Unseen synonyms outside the configured keyword sets will conservatively fall back to `abstain`.
- **Small synthetic corpus:** [practice-data.csv](practice-data.csv) repeats 3 canonical cases 8 times (24 rows), and [data/held-out-questions.csv](data/held-out-questions.csv) adds 12 synthetic cases. Results demonstrate grounding and abstention mechanics on synthetic inputs rather than real-world support traffic.
- **Exact-template reference answers:** Grounding scores reward matching the verified KB reference answers verbatim; paraphrased but factually equivalent free-form answers are not evaluated here.

## Navigation

See [USER_MANUAL.md](USER_MANUAL.md) for a step-by-step guide to navigating every file in this repository and running custom evaluations.
