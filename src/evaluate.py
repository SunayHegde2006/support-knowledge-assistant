"""Grounded support knowledge assistant simulation and response evaluator.

Uses only the reconstructed baseline knowledge base (derived from
practice-data.csv with curated synthetic keywords/guardrails) and
synthetic/supplied inputs. Never makes network calls or silently replaces
missing input fields.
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

NEGATION_WORDS = {"no", "not", "never", "cannot", "cant", "dont", "doesnt", "wont"}


class InputValidationError(ValueError):
    """Raised when input CSV, KB, or dictionary data fails validation."""

    def __init__(self, test_code: str, message: str) -> None:
        super().__init__(message)
        self.test_code = test_code
        self.message = message


@dataclass(frozen=True)
class Prediction:
    action: str
    response: str
    grounding_source: str


def _normalize_text(text: str) -> str:
    """Normalize hyphens, apostrophes, and whitespace for matching."""
    cleaned = text.lower().replace("-", " ").replace("_", " ")
    cleaned = re.sub(r"['\u2019]s\b", "", cleaned)
    cleaned = re.sub(r"['\u2019]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def tokenize(text: str) -> list[str]:
    """Return normalized lowercase alphanumeric tokens without stopwords."""
    raw = re.findall(r"[a-z0-9]+", _normalize_text(text))
    return [tok for tok in raw if tok not in STOPWORDS]


def load_kb(kb_path: Path) -> dict:
    """Load and strictly validate the baseline knowledge base JSON."""
    if not kb_path.exists():
        raise InputValidationError("MISSING_KB", f"Knowledge base not found: {kb_path}")
    kb = json.loads(kb_path.read_text(encoding="utf-8"))
    for key in ("entries", "abstention_response", "allowed_actions"):
        if key not in kb:
            raise InputValidationError("INVALID_KB", f"Missing KB key: {key}")
    if not isinstance(kb["abstention_response"], str) or not kb["abstention_response"].strip():
        raise InputValidationError("INVALID_KB", "KB abstention_response must be non-empty")
    allowed = set(kb["allowed_actions"])
    if not allowed or not kb["entries"]:
        raise InputValidationError("INVALID_KB", "KB allowed_actions and entries must be non-empty")

    for entry in kb["entries"]:
        for req in ("kb_id", "intent", "reference_answer", "expected_action"):
            val = entry.get(req)
            if not isinstance(val, str) or not val.strip():
                raise InputValidationError("INVALID_KB", f"KB entry missing '{req}'")
        if entry["expected_action"] not in allowed:
            raise InputValidationError(
                "INVALID_KB",
                f"KB entry {entry['kb_id']} has disallowed action '{entry['expected_action']}'",
            )
    return kb


def verify_data_dictionary(dict_path: Path) -> list[str]:
    """Verify data-dictionary.csv defines the exact REQUIRED_FIELDS."""
    if not dict_path.exists():
        raise InputValidationError("MISSING_DICTIONARY", f"Missing data dictionary: {dict_path}")
    with dict_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    fields = [r.get("field", "").strip() for r in rows]
    if fields != REQUIRED_FIELDS:
        raise InputValidationError(
            "DICTIONARY_MISMATCH",
            f"{dict_path}: expected fields {REQUIRED_FIELDS}, got {fields}",
        )
    return fields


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


def _matches_phrase(norm_text: str, phrase: str) -> bool:
    """Check normalized phrase match allowing simple English plural/verb inflections."""
    norm_phrase = _normalize_text(phrase)
    if " " in norm_phrase:
        pattern = r"\b" + re.escape(norm_phrase) + r"(?:s|es)?\b"
    else:
        pattern = r"\b" + re.escape(norm_phrase) + r"(?:s|es|ed|ing)?\b"
    return re.search(pattern, norm_text) is not None


def predict_grounded_response(question: str, kb: dict) -> Prediction:
    """Simulate a grounded support assistant strictly from the baseline KB."""
    if not question or not question.strip():
        raise InputValidationError("EMPTY_QUESTION", "Question cannot be empty")

    norm_q = _normalize_text(question)

    # 1. Policy guardrail check (unknown/privacy disclosure) takes priority.
    abstain_entries = [e for e in kb["entries"] if e["expected_action"] == "abstain"]
    for entry in abstain_entries:
        for kw in entry.get("strong_keywords", []):
            if _matches_phrase(norm_q, kw):
                return Prediction(
                    action="abstain",
                    response=kb["abstention_response"],
                    grounding_source=f"{entry['kb_id']} ({entry['intent']} guardrail)",
                )

    # 2. Score answerable / routable KB entries: strong keywords carry weight 2,
    #    context keywords carry weight 1; require total >= 2 so broad single context words abstain.
    candidates: list[tuple[int, dict]] = []
    for entry in kb["entries"]:
        if entry["expected_action"] == "abstain":
            continue
        strong_hits = sum(
            1 for kw in entry.get("strong_keywords", []) if _matches_phrase(norm_q, kw)
        )
        ctx_hits = sum(
            1 for kw in entry.get("context_keywords", []) if _matches_phrase(norm_q, kw)
        )
        score = strong_hits * 2 + ctx_hits
        if strong_hits >= 1 and score >= 2:
            candidates.append((score, entry))

    if not candidates:
        return Prediction(
            action="abstain",
            response=kb["abstention_response"],
            grounding_source="none (no_kb_match)",
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    # If more than one non-abstain KB entry passes threshold without clear separation, abstain.
    if len(candidates) > 1:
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
    """Score how well a predicted response is grounded in its cited KB entry and reference."""
    if prediction.action not in kb["allowed_actions"]:
        return 0.0

    if prediction.action == "abstain":
        if (
            expected_action == "abstain"
            and prediction.response == kb["abstention_response"]
            and reference_answer.strip() == kb["abstention_response"]
        ):
            return 1.0
        return 0.0

    # Non-abstain predictions must bind (kb_id, expected_action, reference_answer) together.
    matching_entry = next(
        (
            e
            for e in kb["entries"]
            if e["expected_action"] == prediction.action
            and e["reference_answer"] == prediction.response
            and prediction.grounding_source.startswith(e["kb_id"])
        ),
        None,
    )
    if matching_entry is None:
        return 0.0

    pred_raw = re.findall(r"[a-z0-9]+", _normalize_text(prediction.response))
    ref_raw = re.findall(r"[a-z0-9]+", _normalize_text(reference_answer))
    if (set(pred_raw) & NEGATION_WORDS) != (set(ref_raw) & NEGATION_WORDS):
        return 0.0

    pred_tokens = set(tokenize(prediction.response))
    ref_tokens = set(tokenize(reference_answer))
    if not pred_tokens or not ref_tokens:
        return 0.0
    precision = len(pred_tokens & ref_tokens) / len(pred_tokens)
    recall = len(pred_tokens & ref_tokens) / len(ref_tokens)
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 2)


def score_row(
    row: dict[str, str],
    dataset_split: str,
    kb: dict,
    prediction: Prediction | None = None,
) -> dict[str, str]:
    """Evaluate one validated input record and return an Evaluation Table row dict."""
    for field in REQUIRED_FIELDS:
        if not row.get(field) or not row[field].strip():
            raise InputValidationError("MISSING_VALUE", f"Missing '{field}' in row")

    pred = prediction if prediction is not None else predict_grounded_response(row["question"], kb)
    action_match = pred.action == row["expected_action"]
    g_score = compute_grounding_score(row["expected_action"], row["reference_answer"], pred, kb)
    is_correct = action_match and g_score >= 0.80

    reasons: list[str] = []
    if not action_match:
        reasons.append(f"action_mismatch (expected={row['expected_action']}, got={pred.action})")
    if g_score < 0.80:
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
        "- Baseline KB used: `data/baseline-kb.json` (canonical entries from `practice-data.csv` with curated keywords/guardrails)",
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

    overlap = {r["case_id"] for r in practice_rows} & {r["case_id"] for r in held_out_rows}
    if overlap:
        raise InputValidationError(
            "DUPLICATE_CASE_ID",
            f"Duplicate case_id(s) across practice and held-out datasets: {sorted(overlap)}",
        )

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
    parser.add_argument("--dictionary", type=Path, default=Path("data-dictionary.csv"))
    parser.add_argument("--out-csv", type=Path, default=Path("outputs/evaluation-table.csv"))
    parser.add_argument("--out-summary", type=Path, default=Path("outputs/evaluation-summary.md"))
    parser.add_argument("--verify-schema", action="store_true")
    args = parser.parse_args()

    verify_data_dictionary(args.dictionary)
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
