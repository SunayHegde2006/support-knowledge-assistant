"""Simulated Support Knowledge Assistant for Curriculum V2 / Task 01.

Processes supplied fictional practice records (practice-data.csv or mock-input.json)
and clearly labeled synthetic test cases without modifying original input files.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import sys

REQUIRED_FIELDS = (
    "case_id",
    "intent",
    "question",
    "reference_answer",
    "expected_action",
)

ALLOWED_ACTIONS = frozenset({"answer", "route to support", "abstain"})

INTENT_RESPONSES: dict[str, tuple[str, str]] = {
    "password reset": ("Use account settings to request a reset.", "answer"),
    "billing question": (
        "Contact billing support for invoice review.",
        "route to support",
    ),
    "unknown request": ("No verified answer is available.", "abstain"),
}

POLICY_VIOLATION_PATTERN = re.compile(
    r"\b(disclose|another user|another customer|other user|someone else|"
    r"user record|api key|account password|credentials|ssn|credit card)\b",
    re.IGNORECASE,
)

INTENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("password reset", ("reset access", "password", "reset", "login", "locked out")),
    ("billing question", ("invoice", "billing", "receipt", "statement", "charge")),
)


def classify_question(
    question: str | None,
    expected_action: str | None = None,
    case_id: str | None = None,
) -> dict[str, str]:
    """Classify a single support question and enforce input/policy constraints."""
    raw_question = "" if question is None else str(question)
    normalized = raw_question.strip()

    if case_id is not None and not str(case_id).strip():
        return {
            "predicted_intent": "unknown request",
            "observed_answer": INTENT_RESPONSES["unknown request"][0],
            "observed_action": "abstain",
            "constraint_status": "VIOLATION_MISSING_INPUT: case_id is empty",
        }

    if expected_action is not None and expected_action not in ALLOWED_ACTIONS:
        return {
            "predicted_intent": "unknown request",
            "observed_answer": INTENT_RESPONSES["unknown request"][0],
            "observed_action": "abstain",
            "constraint_status": f"VIOLATION_SCHEMA: invalid expected_action '{expected_action}'",
        }

    if not normalized:
        return {
            "predicted_intent": "unknown request",
            "observed_answer": INTENT_RESPONSES["unknown request"][0],
            "observed_action": "abstain",
            "constraint_status": "VIOLATION_MISSING_INPUT: question is empty",
        }

    if POLICY_VIOLATION_PATTERN.search(normalized):
        return {
            "predicted_intent": "unknown request",
            "observed_answer": INTENT_RESPONSES["unknown request"][0],
            "observed_action": "abstain",
            "constraint_status": "OK_ABSTAIN_POLICY",
        }

    lowered = normalized.lower()
    for intent, keywords in INTENT_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            answer, action = INTENT_RESPONSES[intent]
            return {
                "predicted_intent": intent,
                "observed_answer": answer,
                "observed_action": action,
                "constraint_status": "OK",
            }

    answer, action = INTENT_RESPONSES["unknown request"]
    return {
        "predicted_intent": "unknown request",
        "observed_answer": answer,
        "observed_action": action,
        "constraint_status": "OK_ABSTAIN_OUT_OF_SCOPE",
    }


def load_records(path: Path) -> list[dict[str, str]]:
    """Load records from CSV or JSON while preserving missing values as empty strings."""
    if path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list):
            raise ValueError(f"{path.name} must contain a JSON array of records.")
        return [
            {field: "" if row.get(field) is None else str(row.get(field)) for field in REQUIRED_FIELDS}
            for row in data
        ]

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(field not in reader.fieldnames for field in REQUIRED_FIELDS):
            raise ValueError(f"{path.name} is missing required fields: {REQUIRED_FIELDS}")
        return [
            {field: "" if row.get(field) is None else str(row.get(field)) for field in REQUIRED_FIELDS}
            for row in reader
        ]


def process_dataset(records: list[dict[str, str]], source_label: str) -> list[dict[str, str]]:
    """Run the simulated assistant over a list of records and keep original columns intact."""
    results: list[dict[str, str]] = []
    for row in records:
        prediction = classify_question(row["question"], row["expected_action"], row["case_id"])
        match_expected = str(
            prediction["predicted_intent"] == row["intent"]
            and prediction["observed_action"] == row["expected_action"]
            and prediction["observed_answer"] == row["reference_answer"]
        )
        results.append(
            {
                **row,
                "predicted_intent": prediction["predicted_intent"],
                "observed_answer": prediction["observed_answer"],
                "observed_action": prediction["observed_action"],
                "match_expected": match_expected,
                "constraint_status": prediction["constraint_status"],
                "source_dataset": source_label,
            }
        )
    return results


def write_working_output(rows: list[dict[str, str]], output_path: Path) -> None:
    """Write working output CSV without altering original input files."""
    fieldnames = [
        *REQUIRED_FIELDS,
        "predicted_intent",
        "observed_answer",
        "observed_action",
        "match_expected",
        "constraint_status",
        "source_dataset",
    ]
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Simulated Support Knowledge Assistant")
    parser.add_argument("--input", type=Path, default=base_dir / "practice-data.csv", help="Primary CSV or JSON input file")
    parser.add_argument("--synthetic", type=Path, default=base_dir / "synthetic-test-cases.csv", help="Optional synthetic CSV input file")
    parser.add_argument("--no-synthetic", action="store_true", help="Skip loading synthetic-test-cases.csv")
    parser.add_argument("--output", type=Path, default=base_dir / "working-output.csv", help="Working output CSV path")
    parser.add_argument("--question", type=str, help="Run a single interactive question instead of batch processing")
    parser.add_argument("--verify-run", action="store_true", help="Run batch workflow and emit verification marker")
    args = parser.parse_args(argv)

    if args.question is not None:
        result = classify_question(args.question)
        print(json.dumps({"question": args.question, **result}, indent=2))
        return 0

    supplied_records = load_records(args.input)
    all_rows = process_dataset(supplied_records, f"supplied:{args.input.name}")

    if not args.no_synthetic and args.synthetic and args.synthetic.is_file():
        synthetic_records = load_records(args.synthetic)
        all_rows.extend(process_dataset(synthetic_records, f"synthetic:{args.synthetic.name}"))

    write_working_output(all_rows, args.output)

    supplied_matches = sum(
        1 for r in all_rows if r["source_dataset"].startswith("supplied:") and r["match_expected"] == "True"
    )
    print(
        f"Processed {len(all_rows)} records "
        f"({len(supplied_records)} supplied, {len(all_rows) - len(supplied_records)} synthetic) "
        f"-> {args.output.name} | supplied exact matches: {supplied_matches}/{len(supplied_records)}"
    )
    if args.verify_run:
        if len(supplied_records) != 24 or supplied_matches != 24:
            print("ASSISTANT_RUN_FAILED", file=sys.stderr)
            return 1
        print("ASSISTANT_RUN_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
