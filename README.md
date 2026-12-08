# Support Knowledge Assistant (Simulated)

A zero-dependency Node.js simulated support knowledge assistant built strictly from the supplied synthetic dataset ([practice-data.csv](practice-data.csv)), documenting baseline reconstruction, grounded citations, fallback routing/abstention, input constraint validation, and reproducible test evidence.

## Quick Start

Requires Node.js (tested on `v26.14.0`, zero external packages).

```bash
# 1. Reconstruct baseline and run the packaged demo
node scripts/run-demo.mjs

# 2. Ask the assistant a single question via CLI
node src/assistant.mjs --query "How do I reset access?" --json

# 3. Run automated tests (node:test) and validation suite
node --test tests/assistant.test.mjs
node scripts/run-validation.mjs
```

## Documentation & Navigation

- **[USER_MANUAL.md](USER_MANUAL.md)**: Step-by-step guide to navigating the folder (including all 7 original files), running commands, and reading outputs.
- **[REPORT.md](REPORT.md)**: Demo and evaluation report, original-to-output workflow, validation evidence, assumptions, decisions, and limitations.

## Supplied Reference Files (Preserved Unmodified)

- [task-brief.pdf](task-brief.pdf) — Assignment scope, deliverables, acceptance criteria, and evaluation rubric.
- [learning-guide.pdf](learning-guide.pdf) — Walkthrough, baseline instruction, and validation requirements.
- [submission-checklist.pdf](submission-checklist.pdf) — Verification and submission hygiene checklist.
- [practice-data.csv](practice-data.csv) — Supplied synthetic knowledge base (24 records, 5 fields).
- [data-dictionary.csv](data-dictionary.csv) — Field definitions for `case_id`, `intent`, `question`, `reference_answer`, and `expected_action`.
- [mock-input.json](mock-input.json) — JSON mirror of the 24 synthetic practice records.
- [validation-template.csv](validation-template.csv) — Starter validation table (`T01`–`T03`).

## Key Decisions & Limitations

- **Zero-dependency runtime**: Implemented in plain ES modules ([src/assistant.mjs](src/assistant.mjs)) using deterministic normalized/token-overlap matching instead of external LLMs or databases.
- **Strict constraint enforcement**: Missing/empty inputs and constraint violations (length `> 500`, control characters, or malformed knowledge-base rows) are rejected explicitly; missing values are never silently replaced.
- **Simulated scope**: `practice-data.csv` contains 24 synthetic records representing 3 distinct intent patterns (`answer`, `route to support`, `abstain`). The assistant has no live account, billing, or network access.

