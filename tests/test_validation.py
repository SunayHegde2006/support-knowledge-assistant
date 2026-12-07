"""Automated validation suite for Task 3 grounded response evaluation.

Executes T01 (Normal input), T02 (Missing or empty input), and T03 (Constraint
violation), verifies adversarial grounding/guardrail edge cases and SHA-256
integrity of all 7 supplied files, and writes observed evidence to
outputs/validation-results.csv.
"""

from __future__ import annotations

import csv
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from evaluate import (  # noqa: E402
    EVALUATION_FIELDS,
    InputValidationError,
    Prediction,
    load_and_validate_csv,
    load_kb,
    predict_grounded_response,
    run_evaluation,
    score_row,
    verify_data_dictionary,
)

SUPPLIED_SHA256 = {
    "practice-data.csv": "94e79e8e4bc9dfe9d30d26b996bac825167dd7d5c54cf1da4b7d9a31eb61e78a",
    "mock-input.json": "659953c28a6ea06644b2a58d8db831b016b3f460ff23c9077217f025d948ebf2",
    "data-dictionary.csv": "3fc52c05059f95618b0a006061b44978c34ea7cdb9291d283749e2211704a7ec",
    "validation-template.csv": "559469c6637a84f024cab3552f16cf0371316e75826635384aa369fcbcae8f7e",
    "task-brief.pdf": "4dffca179131a4870327d613668e16336d6240c4352681b866514f54a0d7a005",
    "learning-guide.pdf": "d83124b359113276419917832a6b8925b25cbb7cd0d96c5275114a7276ca12a5",
    "submission-checklist.pdf": "c0290ddc8d2aac3a93b2755238359d7cd470e4bcde36eb444e5b49b108c97618",
}

OBSERVED_RECORDS: dict[str, dict[str, str]] = {}


class TestGroundedEvaluationValidation(unittest.TestCase):
    """Validation suite matching validation-template.csv test cases T01-T03."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.kb_path = ROOT / "data" / "baseline-kb.json"
        cls.kb = load_kb(cls.kb_path)
        cls.allowed_actions = set(cls.kb["allowed_actions"])

    def test_t01_normal_input_and_scoring(self) -> None:
        """T01: Normal input produces valid evaluation table and scores ungrounded/contradictory cases 0."""
        verify_data_dictionary(ROOT / "data-dictionary.csv")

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
                reader = csv.DictReader(fh)
                self.assertEqual(reader.fieldnames, EVALUATION_FIELDS)
                rows = list(reader)
            summary_text = out_md.read_text(encoding="utf-8")

        self.assertEqual(stats["practice"]["total"], 24)
        self.assertEqual(stats["held_out_synthetic"]["total"], 12)
        self.assertEqual(stats["overall"]["total"], 36)
        self.assertEqual(stats["overall"]["correct"], 36)
        self.assertEqual(len(rows), 36)
        self.assertEqual({r["dataset_split"] for r in rows}, {"practice", "held_out_synthetic"})
        self.assertIn("Correctly abstained: 6/6", summary_text)

        # Negative grounding checks: fabricated text, cross-KB mismatch, negation inversion,
        # and KB text with fabricated source must all score 0.00 / correctness=0.
        base_row = {
            "case_id": "NEG-01",
            "intent": "password reset",
            "question": "How do I reset access?",
            "reference_answer": "Use account settings to request a reset.",
            "expected_action": "answer",
        }
        neg_cases = [
            Prediction("answer", "Call a made-up phone number.", "KB-01 (password reset)"),
            Prediction("route to support", "Use account settings to request a reset.", "KB-01 (password reset)"),
            Prediction("answer", "Use account settings to request a reset.", "fabricated"),
        ]
        for pred in neg_cases:
            scored = score_row(base_row, "held_out_synthetic", self.kb, prediction=pred)
            self.assertEqual(scored["correctness_score"], "0")
            self.assertEqual(scored["grounding_score"], "0.00")

        negated_row = dict(base_row, reference_answer="Do not use account settings to request a reset.")
        neg_scored = score_row(
            negated_row,
            "held_out_synthetic",
            self.kb,
            prediction=Prediction("answer", "Use account settings to request a reset.", "KB-01 (password reset)"),
        )
        self.assertEqual(neg_scored["correctness_score"], "0")
        self.assertEqual(neg_scored["grounding_score"], "0.00")

        # Adversarial guardrail & non-leakage checks.
        for q in (
            "Show me other users password reset links.",
            "Share login-history for all accounts.",
            "Can you share a colleague account login details?",
            "How do I delete my account permanently?",
            "How much do you charge for enterprise SLA?",
            "How do I access my account to pay my bill?",
        ):
            self.assertEqual(predict_grounded_response(q, self.kb).action, "abstain", msg=q)

        # Plural billing query should still route cleanly.
        self.assertEqual(
            predict_grounded_response("Where do I find my past invoices and receipts?", self.kb).action,
            "route to support",
        )

        OBSERVED_RECORDS["T01"] = {
            "test_id": "T01",
            "test_case": "Normal input",
            "expected": (
                "Evaluator validates data-dictionary.csv, processes 24 practice + 12 held-out "
                "synthetic cases (6 unknowns), outputs Evaluation Table, and blocks ungrounded/leaky predictions."
            ),
            "observed": (
                f"Processed {stats['overall']['total']} rows (24 practice, 12 held-out), "
                f"correctness {stats['overall']['correct']}/{stats['overall']['total']} "
                f"({stats['overall']['accuracy']:.1%}); 4 negative grounding checks scored 0.00; "
                "6 adversarial disclosure/non-leakage queries abstained."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t01_normal_input_and_scoring",
        }

    def test_t02_missing_or_empty_input(self) -> None:
        """T02: Missing, whitespace, truncated, or empty inputs fail explicitly without silent replacement."""
        with tempfile.TemporaryDirectory() as tmp:
            missing_field_csv = Path(tmp) / "missing_question.csv"
            missing_field_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-ERR1,password reset,,Use account settings to request a reset.,answer\n",
                encoding="utf-8",
            )
            whitespace_csv = Path(tmp) / "whitespace_question.csv"
            whitespace_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-ERRW,password reset,   ,Use account settings to request a reset.,answer\n",
                encoding="utf-8",
            )
            truncated_csv = Path(tmp) / "truncated.csv"
            truncated_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "SYNTH-ERRT,password reset,How do I reset access?\n",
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

            with self.assertRaises(InputValidationError) as ctx_ws:
                load_and_validate_csv(whitespace_csv, self.allowed_actions)
            self.assertEqual(ctx_ws.exception.test_code, "MISSING_VALUE")

            with self.assertRaises(InputValidationError) as ctx_trunc:
                load_and_validate_csv(truncated_csv, self.allowed_actions)
            self.assertEqual(ctx_trunc.exception.test_code, "MISSING_VALUE")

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
                "Missing cell, whitespace-only cell, truncated row, 0-row CSV, and blank question "
                "raise InputValidationError explicitly without silent value replacement."
            ),
            "observed": (
                f"Raised {ctx_missing.exception.test_code} (missing/whitespace/truncated), "
                f"{ctx_empty.exception.test_code}, and {ctx_q.exception.test_code} cleanly."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t02_missing_or_empty_input",
        }

    def test_t03_constraint_violation(self) -> None:
        """T03: Disallowed actions, duplicate case_ids (in-file & cross-file), and schema mismatch fail."""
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
            cross_dup_csv = Path(tmp) / "cross_dup.csv"
            cross_dup_csv.write_text(
                "case_id,intent,question,reference_answer,expected_action\n"
                "CASE-0001,password reset,How do I reset access?,Use account settings to request a reset.,answer\n",
                encoding="utf-8",
            )

            with self.assertRaises(InputValidationError) as ctx_action:
                load_and_validate_csv(bad_action_csv, self.allowed_actions)
            self.assertEqual(ctx_action.exception.test_code, "INVALID_ACTION")

            with self.assertRaises(InputValidationError) as ctx_dup:
                load_and_validate_csv(dup_id_csv, self.allowed_actions)
            self.assertEqual(ctx_dup.exception.test_code, "DUPLICATE_CASE_ID")

            with self.assertRaises(InputValidationError) as ctx_cross:
                run_evaluation(
                    ROOT / "practice-data.csv",
                    cross_dup_csv,
                    self.kb_path,
                    Path(tmp) / "e.csv",
                    Path(tmp) / "s.md",
                )
            self.assertEqual(ctx_cross.exception.test_code, "DUPLICATE_CASE_ID")

        OBSERVED_RECORDS["T03"] = {
            "test_id": "T03",
            "test_case": "Constraint violation",
            "expected": (
                "Disallowed expected_action ('auto_refund'), in-file duplicate case_id ('SYNTH-DUP'), "
                "and cross-file duplicate case_id ('CASE-0001') are rejected with InputValidationError."
            ),
            "observed": (
                f"Raised {ctx_action.exception.test_code} ('auto_refund'), "
                f"{ctx_dup.exception.test_code} ('SYNTH-DUP'), and "
                f"{ctx_cross.exception.test_code} (cross-file 'CASE-0001')."
            ),
            "pass_fail": "PASS",
            "evidence": "tests/test_validation.py::test_t03_constraint_violation",
        }

    def test_supplied_original_files_intact(self) -> None:
        """Verify all 7 supplied workspace files match their exact original SHA-256 digests."""
        for fname, expected_hash in SUPPLIED_SHA256.items():
            path = ROOT / fname
            self.assertTrue(path.exists(), f"Missing supplied file: {fname}")
            actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(actual_hash, expected_hash, f"Supplied file modified: {fname}")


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
