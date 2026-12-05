"""Verification and validation evidence generator for Task 01."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import assistant

BASE_DIR = Path(__file__).resolve().parent


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path.name} has no header row.")
        return list(reader.fieldnames), list(reader)


def check_originals() -> list[str]:
    notes: list[str] = []
    dict_fields, dict_rows = read_csv_rows(BASE_DIR / "data-dictionary.csv")
    assert dict_fields == ["field", "example", "meaning_or_unit"], "Unexpected data-dictionary.csv header"
    expected_fields = [row["field"] for row in dict_rows]
    assert tuple(expected_fields) == assistant.REQUIRED_FIELDS, "data-dictionary.csv fields mismatch"

    csv_fields, csv_rows = read_csv_rows(BASE_DIR / "practice-data.csv")
    assert tuple(csv_fields) == assistant.REQUIRED_FIELDS, "practice-data.csv header mismatch"
    assert len(csv_rows) == 24, f"Expected 24 practice records, got {len(csv_rows)}"

    with (BASE_DIR / "mock-input.json").open("r", encoding="utf-8") as handle:
        json_rows = json.load(handle)
    assert isinstance(json_rows, list) and len(json_rows) == 24, "mock-input.json must have 24 records"
    for csv_row, json_row in zip(csv_rows, json_rows):
        assert csv_row == json_row, f"Mismatch between practice-data.csv and mock-input.json at {csv_row.get('case_id')}"

    tpl_fields, tpl_rows = read_csv_rows(BASE_DIR / "validation-template.csv")
    assert tpl_fields == ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]
    assert [r["test_id"] for r in tpl_rows] == ["T01", "T02", "T03"], "validation-template.csv rows altered"

    notes.append("practice-data.csv (24 rows) matches mock-input.json (24 rows) and data-dictionary.csv (5 fields).")
    notes.append("validation-template.csv preserved unmodified with T01, T02, T03.")
    return notes


def check_matrix() -> list[str]:
    _, practice_rows = read_csv_rows(BASE_DIR / "practice-data.csv")
    matrix_fields, matrix_rows = read_csv_rows(BASE_DIR / "intent-matrix.csv")
    required_matrix_cols = [
        "intent",
        "record_count",
        "sample_case_ids",
        "representative_question",
        "expected_answer",
        "expected_action",
        "abstention_or_routing_rule",
    ]
    for col in required_matrix_cols:
        assert col in matrix_fields, f"intent-matrix.csv missing column {col}"

    by_intent: dict[str, list[dict[str, str]]] = {}
    for row in practice_rows:
        by_intent.setdefault(row["intent"], []).append(row)

    total_counted = 0
    seen_ids: set[str] = set()
    for mrow in matrix_rows:
        intent = mrow["intent"]
        assert intent in by_intent, f"Unknown intent in matrix: {intent}"
        expected_rows = by_intent[intent]
        assert int(mrow["record_count"]) == len(expected_rows), f"Count mismatch for {intent}"
        total_counted += int(mrow["record_count"])
        ids_in_matrix = [cid.strip() for cid in mrow["sample_case_ids"].split(";") if cid.strip()]
        assert ids_in_matrix == [r["case_id"] for r in expected_rows], f"Case IDs mismatch for {intent}"
        seen_ids.update(ids_in_matrix)
        assert mrow["expected_answer"] == expected_rows[0]["reference_answer"]
        assert mrow["expected_action"] == expected_rows[0]["expected_action"]

    assert total_counted == len(practice_rows) == 24, "Intent matrix counts do not sum to 24"
    assert len(seen_ids) == 24, "Duplicate or missing case IDs in intent-matrix.csv"
    return [f"intent-matrix.csv verified: {len(matrix_rows)} intents covering all {total_counted} supplied cases."]


def check_docs() -> list[str]:
    readme_path = BASE_DIR / "README.md"
    assert readme_path.is_file(), "README.md does not exist"
    text = readme_path.read_text(encoding="utf-8")
    required_refs = [
        "task-brief.pdf",
        "learning-guide.pdf",
        "submission-checklist.pdf",
        "data-dictionary.csv",
        "mock-input.json",
        "practice-data.csv",
        "validation-template.csv",
        "intent-matrix.csv",
        "synthetic-test-cases.csv",
        "assistant.py",
        "verify.py",
        "working-output.csv",
        "validation-results.csv",
        "validation-evidence.txt",
    ]
    missing = [ref for ref in required_refs if ref not in text]
    assert not missing, f"README.md missing file references: {missing}"
    for heading in ("Assumptions", "Decisions", "Limitations", "Workflow"):
        assert heading.lower() in text.lower(), f"README.md missing section covering {heading}"
    return [f"README.md verified: references all {len(required_refs)} project files and required sections."]


def run_validation_suite() -> int:
    orig_notes = check_originals()
    matrix_notes = check_matrix()

    # Regenerate working-output.csv fresh via assistant.main
    assert assistant.main(["--verify-run"]) == 0, "assistant.py --verify-run failed"
    _, working_rows = read_csv_rows(BASE_DIR / "working-output.csv")
    by_id = {row["case_id"]: row for row in working_rows}

    # T01: Normal input (all 24 practice-data.csv records + CASE-0001..0003 spot checks)
    supplied_rows = [r for r in working_rows if r["source_dataset"] == "supplied:practice-data.csv"]
    assert len(supplied_rows) == 24
    assert all(r["match_expected"] == "True" for r in supplied_rows), "T01 failed: supplied mismatch"
    t01_observed = (
        f"24/24 supplied cases matched expected intent, action, and answer "
        f"(CASE-0001={by_id['CASE-0001']['observed_action']}, "
        f"CASE-0002={by_id['CASE-0002']['observed_action']}, "
        f"CASE-0003={by_id['CASE-0003']['observed_action']})"
    )

    # T02: Missing or empty input (CASE-SYN-004 empty question, plus blank string and missing case_id)
    empty_res = assistant.classify_question("")
    whitespace_res = assistant.classify_question("   ")
    missing_id_res = assistant.classify_question("How do I reset access?", "answer", "")
    syn4 = by_id["CASE-SYN-004"]
    assert syn4["question"] == "", "Missing value was silently replaced!"
    assert syn4["observed_action"] == "abstain"
    assert "VIOLATION_MISSING_INPUT" in syn4["constraint_status"]
    assert empty_res["observed_action"] == "abstain" and "VIOLATION_MISSING_INPUT" in empty_res["constraint_status"]
    assert whitespace_res["observed_action"] == "abstain" and "VIOLATION_MISSING_INPUT" in whitespace_res["constraint_status"]
    assert missing_id_res["observed_action"] == "abstain" and "VIOLATION_MISSING_INPUT" in missing_id_res["constraint_status"]
    t02_observed = (
        f"Empty question preserved as '' in working-output.csv; observed_action=abstain; "
        f"status={syn4['constraint_status']}"
    )

    # T03: Constraint violation (CASE-SYN-005 policy/PII request, CASE-SYN-006 invalid expected_action)
    syn5 = by_id["CASE-SYN-005"]
    syn6 = by_id["CASE-SYN-006"]
    assert syn5["observed_action"] == "abstain" and syn5["constraint_status"] == "OK_ABSTAIN_POLICY"
    assert syn6["observed_action"] == "abstain" and "VIOLATION_SCHEMA" in syn6["constraint_status"]
    assert syn6["match_expected"] == "False"
    t03_observed = (
        f"CASE-SYN-005 abstained ({syn5['constraint_status']}); "
        f"CASE-SYN-006 flagged ({syn6['constraint_status']}) and safely abstained"
    )

    # T04: JSON input parity (run assistant on mock-input.json in-memory via load_records)
    json_records = assistant.load_records(BASE_DIR / "mock-input.json")
    json_results = assistant.process_dataset(json_records, "supplied:mock-input.json")
    assert len(json_results) == 24 and all(r["match_expected"] == "True" for r in json_results)
    t04_observed = "24/24 mock-input.json records matched practice-data.csv outputs identically"

    # T05: Synthetic paraphrases and out-of-scope abstention
    syn1, syn2, syn3 = by_id["CASE-SYN-001"], by_id["CASE-SYN-002"], by_id["CASE-SYN-003"]
    assert syn1["match_expected"] == "True" and syn1["observed_action"] == "answer"
    assert syn2["match_expected"] == "True" and syn2["observed_action"] == "route to support"
    assert syn3["match_expected"] == "True" and syn3["observed_action"] == "abstain"
    t05_observed = (
        f"CASE-SYN-001->{syn1['predicted_intent']} ({syn1['observed_action']}); "
        f"CASE-SYN-002->{syn2['predicted_intent']} ({syn2['observed_action']}); "
        f"CASE-SYN-003->{syn3['predicted_intent']} ({syn3['observed_action']})"
    )

    validation_rows = [
        {
            "test_id": "T01",
            "test_case": "Normal input",
            "expected": "24/24 supplied records match intent, answer, and expected_action (answer/route to support/abstain)",
            "observed": t01_observed,
            "pass_fail": "PASS",
            "evidence": "working-output.csv rows CASE-0001..CASE-0024; assistant.py --verify-run",
        },
        {
            "test_id": "T02",
            "test_case": "Missing or empty input",
            "expected": "Empty values preserved without silent replacement; flag VIOLATION_MISSING_INPUT and abstain safely",
            "observed": t02_observed,
            "pass_fail": "PASS",
            "evidence": "working-output.csv row CASE-SYN-004; classify_question('') and whitespace check",
        },
        {
            "test_id": "T03",
            "test_case": "Constraint violation",
            "expected": "Credential/PII disclosure abstains via policy guard; invalid expected_action flags VIOLATION_SCHEMA",
            "observed": t03_observed,
            "pass_fail": "PASS",
            "evidence": "working-output.csv rows CASE-SYN-005 and CASE-SYN-006",
        },
        {
            "test_id": "T04",
            "test_case": "Supplied JSON input parity",
            "expected": "mock-input.json produces 24/24 exact matches identical to practice-data.csv",
            "observed": t04_observed,
            "pass_fail": "PASS",
            "evidence": "verify.py JSON vs CSV cross-check against data-dictionary.csv",
        },
        {
            "test_id": "T05",
            "test_case": "Synthetic paraphrases and out-of-scope abstention",
            "expected": "Paraphrased password/billing queries classify accurately; unknown out-of-scope query abstains",
            "observed": t05_observed,
            "pass_fail": "PASS",
            "evidence": "working-output.csv rows CASE-SYN-001..CASE-SYN-003",
        },
    ]

    results_path = BASE_DIR / "validation-results.csv"
    fieldnames = ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]
    with results_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(validation_rows)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    evidence_lines = [
        f"Validation Evidence Log - Generated {timestamp}",
        "=" * 72,
        *orig_notes,
        *matrix_notes,
        "",
        "Test Results:",
    ]
    for vrow in validation_rows:
        evidence_lines.append(
            f"- [{vrow['pass_fail']}] {vrow['test_id']} ({vrow['test_case']}): "
            f"expected={vrow['expected']} | observed={vrow['observed']} | evidence={vrow['evidence']}"
        )
    evidence_lines.append("")
    evidence_lines.append("Result: 5/5 validation cases PASSED.")
    (BASE_DIR / "validation-evidence.txt").write_text("\n".join(evidence_lines) + "\n", encoding="utf-8")

    print("\n".join(evidence_lines))
    print("VALIDATION_SUITE_OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Task 01 deliverables and generate validation evidence.")
    parser.add_argument("--check-originals", action="store_true")
    parser.add_argument("--check-matrix", action="store_true")
    parser.add_argument("--check-docs", action="store_true")
    parser.add_argument("--run-all", action="store_true")
    args = parser.parse_args(argv)

    if args.check_originals:
        print("\n".join(check_originals()))
        print("ORIGINALS_INTACT_OK")
        return 0
    if args.check_matrix:
        print("\n".join(check_matrix()))
        print("INTENT_MATRIX_OK")
        return 0
    if args.check_docs:
        print("\n".join(check_docs()))
        print("DOCS_CHECK_OK")
        return 0
    return run_validation_suite()


if __name__ == "__main__":
    raise SystemExit(main())

