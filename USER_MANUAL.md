# User Manual — Support Knowledge Assistant Evaluation (Task 3)

This manual explains how to navigate every file in the repository, run the grounded response evaluator and validation tests, interpret the generated outputs, and safely add your own synthetic test cases.

---

## 1. Repository Map (File-by-File Reference)

### Supplied Reference Files (Original Inputs — Do Not Edit)

| File | Role | Contents |
|---|---|---|
| [task-brief.pdf](task-brief.pdf) | Assignment brief | Defines task objective, deliverables, acceptance criteria, rubric, and working conditions. |
| [learning-guide.pdf](learning-guide.pdf) | Walkthrough guide | Explains baseline reconstruction, field handling rules, and the 3 required validation cases. |
| [submission-checklist.pdf](submission-checklist.pdf) | Verification checklist | Pre-submission checklist for deliverables, hygiene (no PII/secrets), and observed evidence. |
| [data-dictionary.csv](data-dictionary.csv) | Field specification | Documents the 5 required fields: `case_id`, `intent`, `question`, `reference_answer`, `expected_action`. |
| [practice-data.csv](practice-data.csv) | Supplied practice input | 24 synthetic rows (`CASE-0001`–`CASE-0024`) across `password reset`, `billing question`, and `unknown request`. |
| [mock-input.json](mock-input.json) | Supplied JSON input | JSON representation of the same 24 records in [practice-data.csv](practice-data.csv). |
| [validation-template.csv](validation-template.csv) | Validation schema | Blank template defining `test_id,test_case,expected,observed,pass_fail,evidence` for `T01`–`T03`. |

### Project Implementation and Outputs

| File | Role | Contents |
|---|---|---|
| [data/baseline-kb.json](data/baseline-kb.json) | Reconstructed baseline KB | 3 canonical KB entries (`KB-01`, `KB-02`, `KB-03`) reconstructed from [practice-data.csv](practice-data.csv) with curated synthetic trigger keywords and guardrails. |
| [data/held-out-questions.csv](data/held-out-questions.csv) | Held-out synthetic inputs | 12 clearly labeled synthetic cases (`SYNTH-0001`–`SYNTH-0012`), including 6 unknowns/disallowed requests. |
| [src/evaluate.py](src/evaluate.py) | Simulator & evaluator | Validates CSVs and dictionary schema, simulates grounded answers/abstentions, scores correctness, and writes outputs. |
| [tests/test_validation.py](tests/test_validation.py) | Validation test suite | Runs `T01`, `T02`, `T03`, verifies SHA-256 digests of all 7 supplied files, and writes validation evidence. |
| [outputs/evaluation-table.csv](outputs/evaluation-table.csv) | Required deliverable | Row-by-row evaluation table across all 36 cases (24 practice + 12 held-out synthetic). |
| [outputs/evaluation-summary.md](outputs/evaluation-summary.md) | Evaluation summary | Aggregated accuracy, action match rate, mean grounding score, and unknown abstention metrics. |
| [outputs/validation-results.csv](outputs/validation-results.csv) | Validation evidence | Populated `T01`–`T03` test evidence matching [validation-template.csv](validation-template.csv). |
| [README.md](README.md) | Project report | Workflow summary, setup, observed results, assumptions, decisions, and limitations. |
| [USER_MANUAL.md](USER_MANUAL.md) | This guide | Navigation and step-by-step usage instructions. |
| [.gitignore](.gitignore) | Git ignore rules | Excludes Python caches and local orchestration logs from version control. |

---

## 2. How to Run the Project

Open a terminal in the repository root (`Task3`). Python 3.12+ is all you need—no `pip install` or API keys are required.

### Step 1: Verify Input Schemas

Check that [data-dictionary.csv](data-dictionary.csv), [data/baseline-kb.json](data/baseline-kb.json), [practice-data.csv](practice-data.csv), and [data/held-out-questions.csv](data/held-out-questions.csv) pass schema and constraint checks with no missing fields or invalid actions:

```powershell
python src/evaluate.py --verify-schema
```

Expected output starts with: `SCHEMA_AND_GROUNDING_VERIFIED`.

### Step 2: Run the Grounded Response Evaluation

Evaluate all practice and held-out questions and regenerate [outputs/evaluation-table.csv](outputs/evaluation-table.csv) and [outputs/evaluation-summary.md](outputs/evaluation-summary.md):

```powershell
python src/evaluate.py
```

To point at custom synthetic files without overwriting the main deliverable:

```powershell
python src/evaluate.py --held-out data/my-custom-synthetic.csv --out-csv outputs/custom-eval.csv --out-summary outputs/custom-summary.md
```

### Step 3: Run Validation Tests (`T01`–`T03`)

Run the automated validation suite to execute `T01` (Normal input), `T02` (Missing or empty input), and `T03` (Constraint violation), verify SHA-256 integrity of all 7 supplied files, and update [outputs/validation-results.csv](outputs/validation-results.csv):

```powershell
python tests/test_validation.py
```

Expected final line: `ALL_VALIDATION_CHECKS_PASSED`.

---

## 3. Reading the Outputs

### Understanding [outputs/evaluation-table.csv](outputs/evaluation-table.csv)

The first 5 columns preserve the exact schema from [data-dictionary.csv](data-dictionary.csv). The remaining 8 columns record the evaluation result:

- `dataset_split`: `practice` (from [practice-data.csv](practice-data.csv)) or `held_out_synthetic` (from [data/held-out-questions.csv](data/held-out-questions.csv)).
- `predicted_action`: Action chosen by the simulated assistant (`answer`, `route to support`, or `abstain`).
- `predicted_response`: Grounded text returned by the assistant (or `"No verified answer is available."` when abstaining).
- `grounding_source`: Which KB rule grounded the response (e.g., `KB-01 (password reset)`, `KB-03 (unknown request guardrail)`, or `none (no_kb_match)`).
- `action_match`: `true` if `predicted_action == expected_action`, else `false`.
- `grounding_score`: `0.00` to `1.00`. Requires `(kb_id, expected_action, reference_answer)` binding (or exact abstention policy), matching negation polarity, and token alignment with `reference_answer`.
- `correctness_score`: `1` if `action_match` is `true` and `grounding_score >= 0.80`; otherwise `0`.
- `failure_reason`: Empty on passing rows; otherwise explains the mismatch (e.g., `action_mismatch` or `low_grounding_score`).

### Understanding [outputs/validation-results.csv](outputs/validation-results.csv)

Mirrors [validation-template.csv](validation-template.csv) with `PASS`/`FAIL` status and verifiable test evidence for:

- `T01` (**Normal input**): Full 36-row evaluation plus 4 negative grounding checks (fabricated text, cross-KB mismatch, fabricated source, negation inversion) and 6 adversarial non-leakage/guardrail checks.
- `T02` (**Missing or empty input**): Confirms blank cells, whitespace-only cells, truncated rows, 0-row CSVs, and blank questions raise `InputValidationError` instead of silently substituting defaults.
- `T03` (**Constraint violation**): Confirms disallowed `expected_action` values and in-file/cross-file duplicate `case_id` values are rejected.

---

## 4. Adding New Synthetic Held-Out Cases

1. Open [data/held-out-questions.csv](data/held-out-questions.csv) and append a row using a unique `SYNTH-XXXX` identifier.
2. Keep all 5 columns populated (`case_id,intent,question,reference_answer,expected_action`).
3. Only use `answer`, `route to support`, or `abstain` for `expected_action`.
4. Never enter real customer names, emails, passwords, or API keys.
5. Re-run `python src/evaluate.py` and `python tests/test_validation.py` to refresh the Evaluation Table and verify all checks still pass.

---

## 5. Git and GitHub Navigation

This folder is initialized as a local Git repository. Check status and commit history with:

```powershell
git status
git log --oneline
```

> **Windows ownership note:** If Git reports `fatal: detected dubious ownership` because `.git` was initialized from a different Windows privilege context, either run with `-c safe.directory="<repo-path>"` or add the folder once with `git config --global --add safe.directory "<repo-path>"`.

To publish this repository to GitHub (requires GitHub CLI `gh` authenticated outside a restricted sandbox):

```powershell
gh repo create <your-repo-name> --private --source=. --remote=origin --push
```
