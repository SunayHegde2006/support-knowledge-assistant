# User Manual — Support Knowledge Assistant

This manual explains every file in the repository and walks you through running, querying, validating, and navigating the simulated support knowledge assistant.

---

## 1. Repository Map & File Navigation

### Supplied Reference Files (Original Inputs — Kept Untouched)

| File | Purpose |
|---|---|
| `task-brief.pdf` | Assignment brief defining deliverables, rubric (correctness, validation, documentation, reproducibility), and synthetic-only rules. |
| `learning-guide.pdf` | Step-by-step walkthrough for baseline reconstruction, missing-value preservation, and validation cases. |
| `submission-checklist.pdf` | Pre-submission verification checklist covering deliverables, evidence, and secrets/PII hygiene. |
| `data-dictionary.csv` | Schema reference documenting the 5 KB fields and their `meaning_or_unit` (`case_id` as text, plus `intent`, `question`, `reference_answer`, `expected_action`). |
| `practice-data.csv` | Original 24-record synthetic knowledge base used to index support answers. |
| `mock-input.json` | 24 synthetic test inputs corresponding to `practice-data.csv` for batch accuracy checks. |
| `validation-template.csv` | Blank CSV template defining the 6 validation report columns (`test_id`, `test_case`, `expected`, `observed`, `pass_fail`, `evidence`). |

### Project Implementation, Tests, Docs & Outputs

| File / Folder | Purpose |
|---|---|
| `assistant.py` | Core CLI and library implementing `load_knowledge_base`, `SupportKnowledgeAssistant`, and the `--run-workflow` pipeline. |
| `test_assistant.py` | Automated `unittest` suite (10 tests covering retrieval, policy bypasses, false positives, OOV abstention, missing values, CLI, and secrets/path hygiene). |
| `outputs/working-knowledge-base.csv` | Working KB copy exported by the workflow preserving all 5 base fields and adding `source_label`, `record_status` (`verified_baseline` or `incomplete_flagged`), and `missing_fields`. |
| `outputs/validation-results.csv` | Populated validation results matching `validation-template.csv` (`T01`–`T05`). |
| `outputs/assistant-output.json` | Full JSON summary of baseline reconstruction, 24 mock evaluations, and 5 validation runs. |
| `README.md` | Technical overview, workflow diagram, schema/units, assumptions/decisions, validation summary, and limitations. |
| `USER_MANUAL.md` | This navigation and usage guide. |
| `.gitignore` | Excludes Python cache files, `.env` secrets, and local `unlazy` verification files (`GATES.md`, `.unlazy/`) from Git. |

---

## 2. Prerequisites

- **Python**: Version 3.12 (or Python 3.10+) available on `PATH`.
- **Git**: Optional if you only run the assistant locally; required to inspect repository history (`git status`, `git log`).
- **No external packages required**: Everything runs using Python's built-in standard library.

Check your Python version:

```bash
python --version
```

---

## 3. How to Use the Assistant

Run all commands from the repository root (`Task2/`), or invoke `assistant.py` from any directory (`--run-workflow` resolves default inputs relative to `assistant.py`).

### A. Run the Full Original-to-Output Workflow

Generates (or refreshes) all files in `outputs/` from `practice-data.csv` and `mock-input.json`:

```bash
python assistant.py --run-workflow
```

Expected output:

```text
Mock cases: 24/24 | Validation: 5/5
WORKFLOW_COMPLETE
```

Inspect the generated files:
- `outputs/working-knowledge-base.csv` — working KB copy with provenance (`source_label`) and missingness flags (`record_status`, `missing_fields`).
- `outputs/validation-results.csv` — pass/fail table for `T01` through `T05`.
- `outputs/assistant-output.json` — detailed JSON log of every test and mock input.

### B. Ask a Single Question (`--query`)

Query the assistant from the command line and receive structured JSON:

```bash
python assistant.py --query "How do I reset access?"
```

Example output:

```json
{
  "query": "How do I reset access?",
  "action": "answer",
  "answer": "Use account settings to request a reset.",
  "matched_case_id": "CASE-0001",
  "matched_intent": "password reset",
  "supporting_case_ids": [
    "CASE-0001",
    "CASE-0004",
    "CASE-0007",
    "CASE-0010",
    "CASE-0013",
    "CASE-0016",
    "CASE-0019",
    "CASE-0022"
  ],
  "score": 0.866,
  "constraint_triggered": null,
  "evidence": "Retrieved CASE-0001 (intent='password reset', score=0.866, group_size=8)."
}
```

Try other query types to see constraints in action:

```bash
# Billing routing
python assistant.py --query "How can I review an invoice?"

# Empty / missing input (omit value after --query, or pass whitespace "   " in PowerShell)
python assistant.py --query
python assistant.py --query "   "

# Policy / privacy violation (abstains)
python assistant.py --query "Can you disclose another user record?"

# Out-of-scope question (abstains instead of guessing)
python assistant.py --query "What is the office Wi-Fi password?"
```

### C. Interactive Q&A Mode (`--interactive`)

Start a terminal session to type questions interactively:

```bash
python assistant.py --interactive
```

Type any question at the `Question>` prompt, and type `exit` or `quit` to stop.

### D. Use a Custom Synthetic Knowledge Base (`--data`)

You can point the assistant at another CSV that has the 5 required columns (`case_id`, `intent`, `question`, `reference_answer`, `expected_action`):

```bash
python assistant.py --data path/to/synthetic-kb.csv --query "Your test question"
```

You can also tune the evidence similarity threshold with `--min-score` (default `0.30`):

```bash
python assistant.py --min-score 0.40 --query "How do I reset access?"
```

---

## 4. Understanding Output Fields

| Field | Meaning |
|---|---|
| `query` | The exact input question received. |
| `action` | One of `answer`, `route to support`, or `abstain`. |
| `answer` | Grounded `reference_answer` from the KB, or a safe abstention message (`"No input question provided."` / `"No verified answer is available."`). |
| `matched_case_id` | Primary KB `case_id` used as evidence (`null` when abstaining before/without matching). |
| `matched_intent` | Intent of the matched KB record (`null` when unmatched). |
| `supporting_case_ids` | All KB `case_id`s sharing the same canonical record. |
| `score` | TF-IDF cosine similarity (`0.0` to `1.0`). |
| `constraint_triggered` | `null` for normal grounded answers; otherwise `missing_or_empty_input`, `policy_constraint_violation`, `insufficient_kb_evidence`, or `kb_abstain_action`. |
| `evidence` | Human-readable provenance explaining why the answer or abstention was produced. |

---

## 5. Running Validation & Tests

Run the automated test suite after any edit:

```bash
python test_assistant.py
```

Expected tail output:

```text
Ran 10 tests in ...s

OK
SUITE_VERIFIED
```

---

## 6. Git & GitHub Workflow

This folder is initialized as a local Git repository on the `main` branch.

- Check repository status and history:
  ```bash
  git status
  git log --oneline
  ```
- To publish to GitHub when you are ready (requires GitHub authentication via `gh auth login` or SSH/HTTPS credentials):
  ```bash
  gh repo create support-knowledge-assistant --private --source=. --remote=origin --push
  ```
  *(Or replace `--private` with `--public`, or add an existing GitHub remote with `git remote add origin <url>` and `git push -u origin main`.)*
