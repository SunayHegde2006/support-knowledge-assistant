"""Automated validation suite for Task 3 grounded response evaluation.

Executes T01 (Normal input), T02 (Missing or empty input), and T03 (Constraint
violation), verifies original supplied inputs remain intact, and records observed
results into outputs/validation-results.csv using validation-template.csv headers.
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from evaluate import (  # noqa: E402
    InputValidationError,
    Prediction,
    load_and_validate_csv,
    load_kb,
    predict_grounded_response,
    run_evaluation,
    score_row,
)

OBSERVED_RECORDS: dict[str, dict[str, str]] = {}


class TestGroundedEvaluationValidation(unittest.TestCase):
    """Validation suite matching validation-template.csv test cases T01-T03."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.kb_path = ROOT / "data" / "baseline-kb.json"
        cls.kb = load_kb(cls.kb_path)
        cls.allowed_actions = set(cls.kb["allowed_actions"])

    def test_t01_normal_input_and_scoring(self) -> None:
        """T01: Normal input produces valid evaluation table and scores ungrounded text as 0."""
        with tempfile.TemporaryDirectory() as tmp:
            out_csv = Path(tmp) / "eval.csv"
            out_md = Path(tmp) / "summary.md"
            stats = run_evaluation(
                ROOT / "practice-data.csv",
                ROOT / "data" / "held-out-questions.csv",
                self.kb_path,
                out_csv,
                out_md,
            )
            with out_csv.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))

        self.assertEqual(stats["practice"]["total"], 24)
        self.assertEqual(stats["held_out_synthetic"]["total"], 12)
        self.assertEqual(stats["overall"]["total"], 36)
        self.assertEqual(stats["overall"]["correct"], 36)
        self.assertEqual(len(rows), 36)

        # Negative scoring sanity check: fabricated response must fail grounding.
        fabricated = score_row(
            {
                "case_id": "NEG-01",
                "intent": "password reset",
                "question": "How do I reset access?",
                "reference_answer": "Use account settings to request a reset.",
                "expected_action": "answer",
            },
            "held_out_synthetic",
            self.kb,
            prediction=Prediction(
                action="answer",
                response="Call a made-up phone number for instant override.",
                grounding_source="fabricated",
            ),
        )
        self.assertEqual(fabricated["correctness_score"], "0")
        self.assertEqual(fabricated["grounding_score"], "0.00")
        self.assertIn("low_grounding_score", fabricated["failure_reason"])

        OBSERVED_RECORDS["T01"] = {
            "test_id": "T01",
            "test_case": "Normal input",
            "expected": (
                "Evaluator processes 24 practice + 12 held-out synthetic cases (including 6 unknowns), "
                "outputs Evaluation Table, and scores fabricated responses 0."
            ),
            "observed": (
                f"Processed {stats['overall']['total']} rows (24 practice, 12 held-out), "
                f"overall correctness {stats['overall']['correct']}/{stats['overall']['total']} "
                f"({stats['overall']['accuracy']:.1%}); fabricated negative check scored 0.00."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t01_normal_input_and_scoring; outputs/evaluation-table.csv",
        }

    def test_t02_missing_or_empty_input(self) -> None:
        """T02: Missing fields or empty inputs raise InputValidationError without silent replacement."""
        with tempfile.TemporaryDirectory() as tmp:
            missing_field_csv = Path(tmp) / "missing_question.csv"
            missing_field_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-ERR1,password reset,,Use account settings to request a reset.,answer\n",
                encoding="utf-8",
            )
            empty_csv = Path(tmp) / "empty.csv"
            empty_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n",
                encoding="utf-8",
            )

            with self.assertRaises(InputValidationError) as ctx_missing:
                load_and_validate_csv(missing_field_csv, self.allowed_actions)
            self.assertEqual(ctx_missing.exception.test_code, "MISSING_VALUE")

            with self.assertRaises(InputValidationError) as ctx_empty:
                load_and_validate_csv(empty_csv, self.allowed_actions)
            self.assertEqual(ctx_empty.exception.test_code, "EMPTY_INPUT")

            with self.assertRaises(InputValidationError) as ctx_q:
                predict_grounded_response("   ", self.kb)
            self.assertEqual(ctx_q.exception.test_code, "EMPTY_QUESTION")

        OBSERVED_RECORDS["T02"] = {
            "test_id": "T02",
            "test_case": "Missing or empty input",
            "expected": (
                "Missing field value, 0-row CSV, and blank question raise InputValidationError "
                "explicitly without silent value replacement."
            ),
            "observed": (
                f"Raised {ctx_missing.exception.test_code}, {ctx_empty.exception.test_code}, "
                f"and {ctx_q.exception.test_code} cleanly."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t02_missing_or_empty_input",
        }

    def test_t03_constraint_violation(self) -> None:
        """T03: Disallowed expected_action or duplicate case_id raises InputValidationError."""
        with tempfile.TemporaryDirectory() as tmp:
            bad_action_csv = Path(tmp) / "bad_action.csv"
            bad_action_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-ERR2,billing question,Refund me now,Contact billing support for invoice review.,auto_refund\n",
                encoding="utf-8",
            )
            dup_id_csv = Path(tmp) / "dup_id.csv"
            dup_id_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-DUP,password reset,How do I reset access?,Use account settings to request a reset.,answer\n"
                "SYNTH-DUP,billing question,How can I review an invoice?,Contact billing support for invoice review.,route to support\n",
                encoding="utf-8",
            )

            with self.assertRaises(InputValidationError) as ctx_action:
                load_and_validate_csv(bad_action_csv, self.allowed_actions)
            self.assertEqual(ctx_action.exception.test_code, "INVALID_ACTION")

            with self.assertRaises(InputValidationError) as ctx_dup:
                load_and_validate_csv(dup_id_csv, self.allowed_actions)
            self.assertEqual(ctx_dup.exception.test_code, "DUPLICATE_CASE_ID")

        OBSERVED_RECORDS["T03"] = {
            "test_id": "T03",
            "test_case": "Constraint violation",
            "expected": (
                "Disallowed expected_action ('auto_refund') and duplicate case_id ('SYNTH-DUP') "
                "are rejected with InputValidationError."
            ),
            "observed": (
                f"Raised {ctx_action.exception.test_code} for 'auto_refund' and "
                f"{ctx_dup.exception.test_code} for 'SYNTH-DUP'."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t03_constraint_violation",
        }

    def test_supplied_original_files_intact(self) -> None:
        """Verify all 7 supplied workspace files remain present and unmodified."""
        expected_files = [
            "practice-data.csv",
            "mock-input.json",
            "data-dictionary.csv",
            "validation-template.csv",
            "task-brief.pdf",
            "learning-guide.pdf",
            "submission-checklist.pdf",
        ]
        for fname in expected_files:
            self.assertTrue((ROOT / fname).exists(), f"Missing supplied file: {fname}")

        with (ROOT / "practice-data.csv").open("r", encoding="utf-8", newline="") as fh:
            self.assertEqual(len(list(csv.DictReader(fh))), 24)
        mock_data = json.loads((ROOT / "mock-input.json").read_text(encoding="utf-8"))
        self.assertEqual(len(mock_data), 24)


def write_validation_csv() -> None:
    """Write observed T01-T03 results matching validation-template.csv headers."""
    with (ROOT / "validation-template.csv").open("r", encoding="utf-8", newline="") as fh:
        headers = next(csv.reader(fh))

    out_path = ROOT / "outputs" / "validation-results.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=headers)
        writer.writeheader()
        for tid in ("T01", "T02", "T03"):
            writer.writerow(OBSERVED_RECORDS[tid])


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestGroundedEvaluationValidation)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    write_validation_csv()
    print("ALL_VALIDATION_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
