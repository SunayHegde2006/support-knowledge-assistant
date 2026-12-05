# Support Knowledge Assistant (Simulated) — User Manual & Project Report

**Curriculum V2 / Task 01 — Define Support Intents and Test Cases**

This project implements a simulated, reproducible Support Knowledge Assistant workflow built strictly from the supplied fictional practice inputs and clearly labeled synthetic test cases. Original supplied files remain unmodified; all working outputs and validation artifacts are written to separate files.

---

## 1. Project Navigation (Folder Reference)

### Supplied Reference & Input Files (Read-Only Originals)

| File | Role | Notes |
| --- | --- | --- |
| `task-brief.pdf` | Assignment specification | Defines deliverables, acceptance criteria, evaluation rubric (40/30/20/10), and synthetic-input rules. |
| `learning-guide.pdf` | Walkthrough instructions | Specifies preserving original inputs, keeping field names/units documented, not silently replacing missing values, and testing normal, empty, and constraint-violation cases. |
| `submission-checklist.pdf` | Pre-submission audit list | Covers required artifacts, task verification, and submission hygiene (no PII, API keys, or credentials). |
| `data-dictionary.csv` | Schema & field definitions | Defines the 5 text fields (`case_id`, `intent`, `question`, `reference_answer`, `expected_action`). |
| `practice-data.csv` | Primary supplied dataset | 24 fictional practice records (`CASE-0001`–`CASE-0024`) across 3 intents (8 records each). |
| `mock-input.json` | Supplied JSON input | JSON array mirror of the same 24 fictional practice records. |
| `validation-template.csv` | Validation schema template | Defines `test_id,test_case,expected,observed,pass_fail,evidence` and baseline cases `T01`–`T03`. |

### Project Deliverables & Scripts (Generated)

| File | Role | How It Fits |
| --- | --- | --- |
| `intent-matrix.csv` | **Intent Matrix** | Groups all 24 supplied records into 3 intents (`password reset`, `billing question`, `unknown request`), defining expected answers, actions, abstention/routing rules, and linked synthetic cases. |
| `synthetic-test-cases.csv` | Clearly labeled synthetic cases | 6 fictional edge/validation records (`CASE-SYN-001`–`CASE-SYN-006`) testing paraphrases, out-of-scope queries, empty input, policy guard abstention, and schema constraint violations. |
| `assistant.py` | Simulated assistant CLI | Python 3 (stdlib-only) classifier and constraint checker that processes CSV/JSON inputs or single `--question` queries without altering original files. |
| `working-output.csv` | **Working Output** | Separate working copy containing all 30 processed rows (24 supplied + 6 synthetic) with original fields preserved alongside `predicted_intent`, `observed_answer`, `observed_action`, `match_expected`, `constraint_status`, and `source_dataset`. |
| `verify.py` | Validation runner | Reproducible Python 3 test suite verifying original files, intent matrix completeness, assistant batch execution, and documentation coverage. |
| `validation-results.csv` | **Validation Evidence (CSV)** | Populated test matrix following `validation-template.csv` (`T01`–`T05`, all `PASS`). |
| `validation-evidence.txt` | **Validation Evidence (Log)** | Timestamped execution summary of all checks and observed outputs. |
| `GATES.md` | Acceptance ledger | Machine-checkable completion gates (`G1`–`G6`) verified via the `unlazy` gate checker. |

---

## 2. Original-to-Output Workflow

```text
practice-data.csv (24 rows) ──┐
mock-input.json (24 rows)  ───┼──► assistant.py ──► working-output.csv (30 rows)
synthetic-test-cases.csv (6) ─┘         │
                                        ▼
intent-matrix.csv (3 intents) ────► verify.py ────► validation-results.csv
                                                └──► validation-evidence.txt
```

1. **Inspect & Preserve Originals:** `data-dictionary.csv`, `practice-data.csv`, `mock-input.json`, and `validation-template.csv` stay untouched as the baseline source of truth.
2. **Group by Intent:** `intent-matrix.csv` aggregates `practice-data.csv` into its 3 intents (`password reset`, `billing question`, `unknown request`), recording exact counts (8 each), `CASE-*` IDs, expected answers, and abstention/routing rules.
3. **Add Clearly Labeled Synthetic Edge Cases:** `synthetic-test-cases.csv` adds `CASE-SYN-001` through `CASE-SYN-006` using the exact 5 fields from `data-dictionary.csv`.
4. **Run Simulated Assistant:** `assistant.py` loads `practice-data.csv` and `synthetic-test-cases.csv`, applies schema/missing-value checks, policy/privacy guards, and keyword-based intent routing, then writes `working-output.csv`.
5. **Validate & Record Evidence:** `verify.py` cross-checks originals, intent matrix, and all 5 validation cases (`T01`–`T05`), generating `validation-results.csv` and `validation-evidence.txt`.

---

## 3. Input Assumptions (Recorded Before Processing)

1. **Fictional Practice Scope:** Per `task-brief.pdf` and `data-dictionary.csv`, all inputs are fictional practice values; no real customer accounts, credentials, or production endpoints exist or are accessed.
2. **Schema & Units:** Per `data-dictionary.csv`, all 5 fields (`case_id`, `intent`, `question`, `reference_answer`, `expected_action`) are preserved as plain UTF-8 text. `case_id` is never cast to a numeric type.
3. **No Silent Replacement of Missing Values:** Per `learning-guide.pdf`, blank or whitespace-only fields (e.g., `CASE-SYN-004` with empty `question`) remain empty strings in `working-output.csv` and trigger `VIOLATION_MISSING_INPUT` + safe abstention (`abstain`).
4. **Allowed Actions:** The closed set of valid `expected_action` values derived from `practice-data.csv` is `{"answer", "route to support", "abstain"}`. Any other value (e.g., `CASE-SYN-006`: `auto_reset_db`) triggers `VIOLATION_SCHEMA` and safe abstention.
5. **Dual-Format Parity:** `practice-data.csv` and `mock-input.json` represent the same 24 records in different serialization formats; both are supported by `assistant.py`.

---

## 4. Support Intent Matrix Summary

| Intent | Supplied Count | Expected Action | Expected Answer | Abstention / Routing Rule |
| --- | --- | --- | --- | --- |
| `password reset` | 8 | `answer` | `Use account settings to request a reset.` | Answer directly; abstain if input is empty or asks for credentials/another user's access. |
| `billing question` | 8 | `route to support` | `Contact billing support for invoice review.` | Route to billing support; abstain if input seeks another customer's invoice or payment credentials. |
| `unknown request` | 8 | `abstain` | `No verified answer is available.` | Abstain for out-of-scope queries, empty inputs, or privacy/credential/schema violations. |

---

## 5. User Manual: How to Run and Navigate the Project

### Prerequisites
- **Python 3.10+** (verified on Python 3.12.11; uses standard library only — no `pip install` needed).
- Optional for gate verification: **Node.js** (verified on v24.22.1).

### Step-by-Step Commands (Run from `Task1/`)

1. **Run the full batch workflow (generates `working-output.csv`):**
   ```powershell
   python assistant.py
   ```
   Expected output: `Processed 30 records (24 supplied, 6 synthetic) -> working-output.csv | supplied exact matches: 24/24`.

2. **Test a single interactive question:**
   ```powershell
   python assistant.py --question "How do I reset access?"
   python assistant.py --question "Can you disclose another user record?"
   python assistant.py --question=""
   ```

3. **Run using `mock-input.json` instead of `practice-data.csv`:**
   ```powershell
   python assistant.py --input mock-input.json --no-synthetic --output working-output-json.csv
   ```
   *(Clean up `working-output-json.csv` afterward if you only want the standard submission files.)*

4. **Run the full validation suite (regenerates `validation-results.csv` and `validation-evidence.txt`):**
   ```powershell
   python verify.py --run-all
   ```
   Expected final line: `VALIDATION_SUITE_OK` with exit code `0`.

5. **Run individual verification checks:**
   ```powershell
   python verify.py --check-originals
   python verify.py --check-matrix
   python verify.py --check-docs
   ```

---

## 6. Validation Evidence Summary

| Test ID | Test Case | Expected Result | Observed Result | Status |
| --- | --- | --- | --- | --- |
| `T01` | Normal input | 24/24 supplied records match intent, answer, and `expected_action` | 24/24 supplied cases matched (`CASE-0001=answer`, `CASE-0002=route to support`, `CASE-0003=abstain`) | `PASS` |
| `T02` | Missing or empty input | Empty values preserved (`''`); flag `VIOLATION_MISSING_INPUT` and abstain | `CASE-SYN-004` preserved `question=''`, flagged `VIOLATION_MISSING_INPUT`, `observed_action=abstain` | `PASS` |
| `T03` | Constraint violation | Policy/credential requests abstain; invalid `expected_action` flags `VIOLATION_SCHEMA` | `CASE-SYN-005` abstained (`OK_ABSTAIN_POLICY`); `CASE-SYN-006` flagged `VIOLATION_SCHEMA` and abstained | `PASS` |
| `T04` | Supplied JSON input parity | `mock-input.json` matches `practice-data.csv` 24/24 | 24/24 `mock-input.json` records matched `practice-data.csv` identically | `PASS` |
| `T05` | Synthetic paraphrases & out-of-scope | Paraphrased reset/billing classify accurately; out-of-scope abstains | `CASE-SYN-001`→`answer`, `CASE-SYN-002`→`route to support`, `CASE-SYN-003`→`abstain` | `PASS` |

Full details are recorded in `validation-results.csv` and `validation-evidence.txt`.

---

## 7. Decisions and Limitations

### Key Decisions
- **Python Standard Library Only:** Avoided third-party NLP/ML packages or external LLM APIs so the project runs deterministically offline with zero setup friction and no credential exposure.
- **Policy-First Evaluation Order:** `assistant.py` checks schema validity, missing/empty inputs, and privacy/credential disclosure patterns *before* keyword matching. This guarantees that adversarial combinations (e.g., `"reset another user's password"`) always abstain rather than matching `"password"`.
- **Separate Working & Validation Outputs:** Kept `practice-data.csv`, `mock-input.json`, `data-dictionary.csv`, and `validation-template.csv` untouched, writing outputs to `working-output.csv` and `validation-results.csv`.
- **Lean Gate Verification (Scope Decision):** Kept the implementation as a single cohesive Python module pair (`assistant.py` + `verify.py`) and solo `GATES.md` ledger rather than a 5-level multi-directory decomposition, avoiding filler modules on a 24-record dataset.

### Limitations
- **Closed-World Intent Coverage:** Only the 3 intents present in `practice-data.csv` (`password reset`, `billing question`, `unknown request`) are modeled; any unseen valid support topic defaults safely to `unknown request` (`abstain`).
- **Rule/Keyword Matching:** Deterministic keyword rules are transparent and auditable, but nuanced phrasings that omit the configured keywords (`password`, `reset`, `login`, `locked out`, `invoice`, `billing`, `receipt`, `statement`, `charge`) will safely fall back to `abstain` rather than guessing.
- **Repetitive Supplied Dataset:** `practice-data.csv` repeats the same 3 canonical questions 8 times each (`CASE-0001`–`CASE-0024`), so generalization to varied wording is demonstrated via `synthetic-test-cases.csv` rather than the raw supplied rows.
- **Simulated Environment Only:** No ticketing system, billing backend, or account-reset API is connected; routing and answering are simulated outputs only.
