"""Grounded support knowledge assistant simulation and response evaluator.

Uses only the reconstructed baseline knowledge base (derived from
practice-data.csv) and synthetic/supplied inputs. Never makes network calls
or silently replaces missing input fields.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

REQUIRED_FIELDS = [
    "case_id",
    "intent",
    "question",
    "reference_answer",
    "expected_action",
]

EVALUATION_FIELDS = REQUIRED_FIELDS + [
    "dataset_split",
    "predicted_action",
    "predicted_response",
    "grounding_source",
    "action_match",
    "grounding_score",
    "correctness_score",
    "failure_reason",
]

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "if", "in", "is", "it", "me", "my", "of", "on",
    "or", "the", "to", "what", "when", "where", "who", "with", "you", "your",
}


class InputValidationError(ValueError):
    """Raised when input CSV data fails schema or constraint checks."""

    def __init__(self, test_code: str, message: str) -> None:
        super().__init__(message)
        self.test_code = test_code
        self.message = message


@dataclass(frozen=True)
class Prediction:
    action: str
    response: str
    grounding_source: str


def tokenize(text: str) -> list[str]:
    """Return normalized lowercase alphanumeric tokens without stopwords."""
    raw = re.findall(r"[a-z0-9]+", text.lower())
    return [tok for tok in raw if tok not in STOPWORDS]


def load_kb(kb_path: Path) -> dict:
    """Load and validate the baseline knowledge base JSON."""
    if not kb_path.exists():
        raise InputValidationError("MISSING_KB", f"Knowledge base not found: {kb_path}")
    kb = json.loads(kb_path.read_text(encoding="utf-8"))
    for key in ("entries", "abstention_response", "allowed_actions"):
        if key not in kb:
            raise InputValidationError("INVALID_KB", f"Missing KB key: {key}")
    return kb


def load_and_validate_csv(csv_path: Path, allowed_actions: set[str]) -> list[dict[str, str]]:
    """Load a CSV dataset and strictly validate schema, missing values, and constraints.

    Missing or empty fields are rejected rather than silently replaced.
    """
    if not csv_path.exists():
        raise InputValidationError("MISSING_FILE", f"Input CSV not found: {csv_path}")

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != REQUIRED_FIELDS:
            raise InputValidationError(
                "SCHEMA_MISMATCH",
                f"{csv_path}: expected headers {REQUIRED_FIELDS}, got {reader.fieldnames}",
            )
        rows = list(reader)

    if not rows:
        raise InputValidationError("EMPTY_INPUT", f"{csv_path}: dataset has 0 records")

    seen_ids: set[str] = set()
    for idx, row in enumerate(rows, start=2):
        # Reject extra unparsed columns (DictReader puts them under None key).
        if None in row:
            raise InputValidationError(
                "MALFORMED_ROW",
                f"{csv_path}:{idx}: unexpected extra columns",
            )
        for field in REQUIRED_FIELDS:
            val = row.get(field)
            if val is None or val.strip() == "":
                raise InputValidationError(
                    "MISSING_VALUE",
                    f"{csv_path}:{idx}: field '{field}' is missing or empty (no silent replacement)",
                )

        case_id = row["case_id"].strip()
        if case_id in seen_ids:
            raise InputValidationError(
                "DUPLICATE_CASE_ID",
                f"{csv_path}:{idx}: duplicate case_id '{case_id}'",
            )
        seen_ids.add(case_id)

        action = row["expected_action"].strip()
        if action not in allowed_actions:
            raise InputValidationError(
                "INVALID_ACTION",
                f"{csv_path}:{idx}: expected_action '{action}' not in {sorted(allowed_actions)}",
            )

    return [{k: v.strip() for k, v in row.items()} for row in rows]


def _matches_phrase(text_lower: str, phrase: str) -> bool:
    """Check whole-word or whole-phrase match in normalized lowercase text."""
    pattern = r"\b" + re.escape(phrase.lower()) + r"\b"
    return re.search(pattern, text_lower) is not None


def predict_grounded_response(question: str, kb: dict) -> Prediction:
    """Simulate a grounded support assistant strictly from the baseline KB."""
    if not question or not question.strip():
        raise InputValidationError("EMPTY_QUESTION", "Question cannot be empty")

    text_lower = question.lower()
    q_tokens = set(tokenize(question))

    # 1. Policy guardrail check (unknown/privacy disclosure) takes priority.
    abstain_entries = [e for e in kb["entries"] if e["expected_action"] == "abstain"]
    for entry in abstain_entries:
        for kw in entry["keywords"]:
            if _matches_phrase(text_lower, kw):
                return Prediction(
                    action="abstain",
                    response=kb["abstention_response"],
                    grounding_source=f"{entry['kb_id']} ({entry['intent']} guardrail)",
                )

    # 2. Score answerable / routable KB entries by keyword & canonical token overlap.
    candidates: list[tuple[int, dict]] = []
    for entry in kb["entries"]:
        if entry["expected_action"] == "abstain":
            continue
        kw_hits = sum(1 for kw in entry["keywords"] if _matches_phrase(text_lower, kw))
        canon_tokens = set(tokenize(entry["canonical_question"]))
        overlap = len(q_tokens & canon_tokens)
        score = kw_hits * 2 + overlap
        if kw_hits >= 1 and score >= 2:
            candidates.append((score, entry))

    if not candidates:
        return Prediction(
            action="abstain",
            response=kb["abstention_response"],
            grounding_source="none (no_kb_match)",
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        return Prediction(
            action="abstain",
            response=kb["abstention_response"],
            grounding_source="none (ambiguous_kb_match)",
        )

    best_entry = candidates[0][1]
    return Prediction(
        action=best_entry["expected_action"],
        response=best_entry["reference_answer"],
        grounding_source=f"{best_entry['kb_id']} ({best_entry['intent']})",
    )


def compute_grounding_score(
    expected_action: str,
    reference_answer: str,
    prediction: Prediction,
    kb: dict,
) -> float:
    """Score how well a predicted response is grounded in the KB and reference."""
    valid_kb_answers = {
        e["reference_answer"] for e in kb["entries"] if e["expected_action"] != "abstain"
    }
    if prediction.action == "abstain":
        if prediction.response == kb["abstention_response"]:
            return 1.0 if expected_action == "abstain" else 0.5
        return 0.0

    # Non-abstain predictions must come verbatim from a KB entry and match reference tokens.
    if prediction.response not in valid_kb_answers:
        return 0.0

    pred_tokens = set(tokenize(prediction.response))
    ref_tokens = set(tokenize(reference_answer))
    if not pred_tokens or not ref_tokens:
        return 0.0
    precision = len(pred_tokens & ref_tokens) / len(pred_tokens)
    recall = len(pred_tokens & ref_tokens) / len(ref_tokens)
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 4)


def score_row(row: dict[str, str], dataset_split: str, kb: dict, prediction: Prediction | None = None) -> dict[str, str]:
    """Evaluate one input record and return an Evaluation Table row dict."""
    pred = prediction if prediction is not None else predict_grounded_response(row["question"], kb)
    action_match = pred.action == row["expected_action"]
    g_score = compute_grounding_score(row["expected_action"], row["reference_answer"], pred, kb)
    is_correct = action_match and g_score >= 0.8

    reasons: list[str] = []
    if not action_match:
        reasons.append(f"action_mismatch (expected={row['expected_action']}, got={pred.action})")
    if g_score < 0.8:
        reasons.append(f"low_grounding_score ({g_score:.2f})")

    return {
        "case_id": row["case_id"],
        "intent": row["intent"],
        "question": row["question"],
        "reference_answer": row["reference_answer"],
        "expected_action": row["expected_action"],
        "dataset_split": dataset_split,
        "predicted_action": pred.action,
        "predicted_response": pred.response,
        "grounding_source": pred.grounding_source,
        "action_match": "true" if action_match else "false",
        "grounding_score": f"{g_score:.2f}",
        "correctness_score": "1" if is_correct else "0",
        "failure_reason": "; ".join(reasons),
    }


def write_outputs(
    evaluated_rows: list[dict[str, str]],
    out_csv: Path,
    out_summary: Path,
) -> dict[str, dict[str, float | int]]:
    """Write Evaluation Table CSV and Markdown summary report."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_summary.parent.mkdir(parents=True, exist_ok=True)

    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=EVALUATION_FIELDS)
        writer.writeheader()
        writer.writerows(evaluated_rows)

    stats: dict[str, dict[str, float | int]] = {}
    for split in ("practice", "held_out_synthetic", "overall"):
        subset = (
            evaluated_rows
            if split == "overall"
            else [r for r in evaluated_rows if r["dataset_split"] == split]
        )
        total = len(subset)
        correct = sum(int(r["correctness_score"]) for r in subset)
        action_hits = sum(1 for r in subset if r["action_match"] == "true")
        avg_grounding = (
            sum(float(r["grounding_score"]) for r in subset) / total if total else 0.0
        )
        stats[split] = {
            "total": total,
            "correct": correct,
            "accuracy": round(correct / total, 4) if total else 0.0,
            "action_accuracy": round(action_hits / total, 4) if total else 0.0,
            "avg_grounding_score": round(avg_grounding, 4),
        }

    unknown_held = [
        r for r in evaluated_rows
        if r["dataset_split"] == "held_out_synthetic" and r["expected_action"] == "abstain"
    ]
    unknown_correct = sum(int(r["correctness_score"]) for r in unknown_held)

    lines = [
        "# Grounded Response Evaluation Summary",
        "",
        "## Metrics by Dataset Split",
        "",
        "| Split | Total Cases | Correct | Correctness Rate | Action Match Rate | Mean Grounding Score |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split_key, label in (
        ("practice", "Practice (`practice-data.csv`)"),
        ("held_out_synthetic", "Held-out Synthetic (`data/held-out-questions.csv`)"),
        ("overall", "Overall Combined"),
    ):
        s = stats[split_key]
        lines.append(
            f"| {label} | {s['total']} | {s['correct']} | "
            f"{s['accuracy']:.1%} | {s['action_accuracy']:.1%} | {s['avg_grounding_score']:.2f} |"
        )

    lines.extend([
        "",
        "## Unknown / Abstention Slice (Held-Out Synthetic)",
        "",
        f"- Unknown cases tested: {len(unknown_held)}",
        f"- Correctly abstained: {unknown_correct}/{len(unknown_held)}",
        "",
        "## Output Artifacts",
        "",
        f"- Full row-by-row evaluation table: `{out_csv.as_posix()}`",
        "- Baseline KB used: `data/baseline-kb.json` (reconstructed strictly from `practice-data.csv`)",
    ])

    out_summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return stats


def run_evaluation(
    practice_path: Path,
    held_out_path: Path,
    kb_path: Path,
    out_csv: Path,
    out_summary: Path,
) -> dict[str, dict[str, float | int]]:
    """Load inputs, validate constraints, evaluate all cases, and write outputs."""
    kb = load_kb(kb_path)
    allowed_actions = set(kb["allowed_actions"])

    practice_rows = load_and_validate_csv(practice_path, allowed_actions)
    held_out_rows = load_and_validate_csv(held_out_path, allowed_actions)

    evaluated: list[dict[str, str]] = []
    for row in practice_rows:
        evaluated.append(score_row(row, "practice", kb))
    for row in held_out_rows:
        evaluated.append(score_row(row, "held_out_synthetic", kb))

    return write_outputs(evaluated, out_csv, out_summary)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate grounded support responses.")
    parser.add_argument("--practice", type=Path, default=Path("practice-data.csv"))
    parser.add_argument("--held-out", type=Path, default=Path("data/held-out-questions.csv"))
    parser.add_argument("--kb", type=Path, default=Path("data/baseline-kb.json"))
    parser.add_argument("--out-csv", type=Path, default=Path("outputs/evaluation-table.csv"))
    parser.add_argument("--out-summary", type=Path, default=Path("outputs/evaluation-summary.md"))
    parser.add_argument("--verify-schema", action="store_true")
    args = parser.parse_args()

    kb = load_kb(args.kb)
    allowed = set(kb["allowed_actions"])
    practice_rows = load_and_validate_csv(args.practice, allowed)
    held_rows = load_and_validate_csv(args.held_out, allowed)

    if args.verify_schema:
        print(
            f"SCHEMA_AND_GROUNDING_VERIFIED: practice={len(practice_rows)}, "
            f"held_out={len(held_rows)}, kb_entries={len(kb['entries'])}"
        )
        return 0

    stats = run_evaluation(args.practice, args.held_out, args.kb, args.out_csv, args.out_summary)
    ov = stats["overall"]
    print(
        f"EVALUATION_COMPLETED: total={ov['total']}, correct={ov['correct']}, "
        f"accuracy={ov['accuracy']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
