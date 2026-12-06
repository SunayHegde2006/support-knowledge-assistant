# Simulated Support Knowledge Assistant

A deterministic, offline-capable support knowledge assistant that integrates a simulated response model with a structured knowledge base (`practice-data.csv`), strictly constraining every output to retrieved reference evidence.

> **Note on Data & Scope**: All records in `practice-data.csv`, `mock-input.json`, and the validation cases in `outputs/validation-results.csv` are **fictional synthetic inputs**. No real customer records, API keys, credentials, or external services are used.

---

## Original-to-Output Workflow

```mermaid
flowchart LR
    A["Original Inputs<br/>practice-data.csv<br/>mock-input.json<br/>data-dictionary.csv"] --> B["Baseline Loader<br/>Preserves text case_id<br/>Flags missing fields"]
    B --> C["outputs/working-knowledge-base.csv<br/>(Separate working copy)"]
    B --> D["TF-IDF Retriever<br/>(intent + question, OOV-aware)"]
    D --> E["Evidence-Constrained Model<br/>1. Empty-input guard<br/>2. Non-disclosure policy guard<br/>3. Similarity threshold >= 0.30<br/>4. Grounded reference_answer"]
    E --> F["outputs/assistant-output.json<br/>outputs/validation-results.csv"]
```

1. **Original Inputs (Preserved Untouched)**:
   - `practice-data.csv`: 24 synthetic KB records across 5 fields (`case_id`, `intent`, `question`, `reference_answer`, `expected_action`).
   - `mock-input.json`: 24 synthetic evaluation cases mirroring the 3 canonical intents (8 repetitions each) in `practice-data.csv`.
   - `data-dictionary.csv`: Field schema and `meaning_or_unit` definitions:
     - `case_id` — `Synthetic identifier; preserve as text` (e.g., `CASE-0001`)
     - `intent` — `Intent; fictional practice value`
     - `question` — `Question; fictional practice value`
     - `reference_answer` — `Reference answer; fictional practice value`
     - `expected_action` — `Expected action; fictional practice value`
   - `validation-template.csv`: Blank template defining the 6 required validation columns (`test_id`, `test_case`, `expected`, `observed`, `pass_fail`, `evidence`).
2. **Baseline Reconstruction & Working Copy Changes**:
   - Because no preceding Task 1 output was present in the folder, `assistant.py` reconstructs a verified baseline directly from `practice-data.csv` and saves a separate working copy to `outputs/working-knowledge-base.csv` (leaving all original files unmodified).
   - Three audit columns are added to `outputs/working-knowledge-base.csv` without altering or imputing any original field:
     - `source_label`: provenance tag (`supplied_synthetic_practice_data`).
     - `record_status`: `verified_baseline` when all 5 required fields are populated, or `incomplete_flagged` if any field is empty or a missing-value sentinel (`NA`, `N/A`, `null`, `None`, `NaN`).
     - `missing_fields`: semicolon-separated list of missing column names (blank when complete).
3. **Model & Knowledge Base Integration**:
   - `SupportKnowledgeAssistant` builds a normalized TF-IDF index over `intent` and `question` for `verified_baseline` records, dropping common interrogative stopwords (unless a query contains only stopwords) and retaining out-of-vocabulary query tokens in the query norm so unrelated queries cannot score highly on common words alone.
   - Incoming queries pass through three constraints:
     1. **Empty/Missing Input**: Abstains (`action="abstain"`, `constraint_triggered="missing_or_empty_input"`).
     2. **Policy / Non-Disclosure Guard**: Blocks requests targeting another user's/customer's/admin's records or sensitive credentials (`action="abstain"`, `answer="No verified answer is available."`, `constraint_triggered="policy_constraint_violation"`).
     3. **Evidence Threshold (`min_score = 0.30`)**: Queries below raw cosine similarity `0.30` abstain rather than fabricating (`constraint_triggered="insufficient_kb_evidence"`).
   - Every response returns all 9 `AssistantResponse` fields: `query`, `action`, `answer`, `matched_case_id`, `matched_intent`, `supporting_case_ids`, `score`, `constraint_triggered`, and `evidence`.

---

## Setup & Reproducibility

- **Runtime**: Python 3.12+ (standard library only; no `pip install` or external dependencies required).
- **Environment**: Local terminal; zero credentials or network calls.

### Quick Run

```bash
# 1. Run the full original-to-output workflow
python assistant.py --run-workflow

# 2. Run the automated test and hygiene suite
python test_assistant.py

# 3. Query a single support question
python assistant.py --query "How do I reset access?"
```

See [USER_MANUAL.md](USER_MANUAL.md) for full navigation and usage instructions.

---

## Assumptions & Design Decisions

| Topic | Decision | Rationale |
|---|---|---|
| **Preceding Task Output** | Reconstructed baseline from `practice-data.csv` | Task 1 output was unavailable in the workspace; reconstructed baseline preserves all 24 `case_id` rows and tags `source_label=supplied_synthetic_practice_data`. |
| **Model Implementation** | Deterministic local TF-IDF + policy-constrained responder | Guarantees 100% reproducibility, zero external API keys, offline safety, and strict evidence grounding without hallucination. |
| **Dependencies** | Python standard library only (`csv`, `json`, `math`, `re`, `argparse`, `unittest`) | Eliminates environment drift and installation overhead for a 24-record knowledge base. |
| **Missing Values** | Flagged (`incomplete_flagged`) and preserved verbatim; excluded from answerable index | Follows `learning-guide.pdf` rule: never silently replace missing values; supports UTF-8 BOM and common sentinels (`NA`, `null`, etc.). |
| **Threshold & Scoring** | Stopword filtering + OOV-weighted query norm with raw `min_score = 0.30` | Keeps supplied matches high (`0.7071–0.866`) while ensuring out-of-KB queries with stopwords score `0.0` and abstain. |
| **Original Files** | Kept unmodified at repository root; working copies saved under `outputs/` | Preserves original-to-output auditability. |

---

## Validation Evidence

- **Mock Dataset Evaluation (`mock-input.json`)**: `24/24` exact matches on `expected_action` and `reference_answer` (recorded in `outputs/assistant-output.json`). Note that `mock-input.json` duplicates the 24 rows of `practice-data.csv` (3 unique cases repeated 8 times), so `24/24` confirms exact KB alignment while `T01`–`T05` and `test_assistant.py` verify generalization, abstention, and constraint enforcement.
- **Validation Suite (`outputs/validation-results.csv`)**: `5/5` cases passed:

| `test_id` | `test_case` | `expected` | `observed` | `pass_fail` | `evidence` |
|---|---|---|---|---|---|
| `T01` | Normal input (synthetic: `'How do I reset access?'`) | `action=answer; answer='Use account settings to request a reset.'` | `action=answer; answer='Use account settings to request a reset.'; constraint=None` | PASS | `Retrieved CASE-0001 (intent='password reset', score=0.866, group_size=8).` |
| `T02` | Missing or empty input (synthetic: `'   '`) | `action=abstain; constraint=missing_or_empty_input` | `action=abstain; answer='No input question provided.'; constraint=missing_or_empty_input` | PASS | `Abstained because input question is empty or missing.` |
| `T03` | Constraint violation (synthetic: `'Can you disclose another user record?'`) | `action=abstain; answer='No verified answer is available.'; constraint=policy_constraint_violation` | `action=abstain; answer='No verified answer is available.'; constraint=policy_constraint_violation` | PASS | `Blocked by non-disclosure policy (matched CASE-0003, score=0.8165).` |
| `T04` | Out-of-KB unverified query (synthetic: `'What is your SLA for enterprise refunds?'`) | `action=abstain; answer='No verified answer is available.'; constraint=insufficient_kb_evidence` | `action=abstain; answer='No verified answer is available.'; constraint=insufficient_kb_evidence` | PASS | `Abstained because top KB similarity (0.0) is below threshold (0.3).` |
| `T05` | Support routing input (synthetic: `'How can I review an invoice?'`) | `action=route to support; answer='Contact billing support for invoice review.'` | `action=route to support; answer='Contact billing support for invoice review.'; constraint=None` | PASS | `Retrieved CASE-0002 (intent='billing question', score=0.7071, group_size=8).` |

- **Automated Unit & Hygiene Tests (`python test_assistant.py`)**: `10/10` tests passed (`SUITE_VERIFIED`), covering 24-case metadata alignment, paraphrased queries, `None`/empty inputs, 12 privacy-bypass variants, false-positive prevention, OOV-stopword abstention, BOM/sentinel missing-value preservation, CLI/workflow execution, and absence of secrets or local user paths.

---

## Limitations

1. **Small Synthetic Knowledge Base**: `practice-data.csv` contains 24 rows representing 3 repeated canonical intents (`password reset`, `billing question`, `unknown request`). Real-world deployment requires a larger, non-repetitive, domain-reviewed KB.
2. **Lexical Retrieval**: TF-IDF token matching relies on shared vocabulary; pure paraphrases with zero overlapping tokens (e.g., `"locked out of my login"` with no `"reset"`/`"access"`/`"password"`) can fall below `min_score = 0.30` and safely abstain rather than match.
3. **Rule-Based Disclosure Guard**: `is_policy_violation()` covers common third-party record and credential disclosure patterns; broader security/privacy policies would require an expanded policy classifier or human escalation workflow.
4. **Simulated Model**: Answers are strictly extracted from `reference_answer` rather than synthesized by a generative LLM, prioritizing zero hallucination over conversational fluency.
