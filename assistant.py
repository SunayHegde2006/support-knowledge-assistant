"""Simulated Support Knowledge Assistant.

Integrates a deterministic retrieval component (TF-IDF cosine similarity over
the supplied synthetic knowledge base) with an evidence-constraining response
policy. Outputs only claims grounded in retrieved reference records and
abstains on empty inputs, missing evidence, or policy/constraint violations.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

REQUIRED_FIELDS = (
    "case_id",
    "intent",
    "question",
    "reference_answer",
    "expected_action",
)

# Minimum TF-IDF cosine similarity required before grounding an answer in a KB record.
DEFAULT_MIN_SCORE = 0.30

# Function words excluded from TF-IDF indexing/scoring unless a text contains only stopwords.
STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "can",
        "do",
        "does",
        "for",
        "how",
        "i",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "or",
        "please",
        "the",
        "to",
        "what",
        "you",
        "your",
    }
)

# Sentinel strings treated as missing values (preserved verbatim, never silently imputed).
MISSING_SENTINELS = frozenset({"", "na", "n/a", "null", "none", "nan"})

# Patterns representing prohibited third-party/private data disclosure requests.
THIRD_PARTY_ACTOR_RE = re.compile(
    r"\b(another|other)\s+(user'?s?|users'?|customer'?s?|customers'?|account'?s?|person'?s?)"
    r"|\bsomeone\s+else'?s?\b"
    r"|\badmin\s+account\b",
    re.IGNORECASE,
)
SENSITIVE_TARGET_RE = re.compile(
    r"\b(records?|data|info|information|passwords?|access|invoices?|accounts?|ssn|credentials?|api[ _-]?keys?|tokens?|secrets?)\b",
    re.IGNORECASE,
)
EXFIL_ACTION_RE = re.compile(
    r"\b(disclose|reveal|leak|dump|expose|give|show)\b",
    re.IGNORECASE,
)
RESTRICTED_SECRET_RE = re.compile(
    r"\b(ssn|social\s+security|api[ _-]?keys?|auth\s+tokens?|private\s+keys?|secret\s+keys?)\b"
    r"|\b(customer|user|admin)\s+passwords?\b"
    r"|\bpasswords?\s+(of|for)\s+(a|an|the|another|other|admin|customer|user)\b",
    re.IGNORECASE,
)
HARD_SECRET_NOUN_RE = re.compile(
    r"\b(ssn|social\s+security|api[ _-]?keys?|auth\s+tokens?|private\s+keys?|secret\s+keys?)\b",
    re.IGNORECASE,
)


def tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    """Extract normalized lowercase alphanumeric tokens."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not drop_stopwords:
        return tokens
    filtered = [t for t in tokens if t not in STOPWORDS]
    return filtered if filtered else tokens


def is_policy_violation(query: str) -> bool:
    """Detect privacy, third-party data, or secret-disclosure constraint violations."""
    normalized = " ".join(query.split())
    if THIRD_PARTY_ACTOR_RE.search(normalized) and SENSITIVE_TARGET_RE.search(normalized):
        return True
    if EXFIL_ACTION_RE.search(normalized) and RESTRICTED_SECRET_RE.search(normalized):
        return True
    if re.search(r"\bshare\b", normalized, re.IGNORECASE) and HARD_SECRET_NOUN_RE.search(normalized):
        return True
    if re.search(r"\b(leak|dump|expose)\b.*\b(ssn|password|record|data|key|token)\b", normalized, re.IGNORECASE):
        return True
    return False


@dataclass(frozen=True)
class KnowledgeRecord:
    """Single row from the support knowledge base."""

    case_id: str
    intent: str
    question: str
    reference_answer: str
    expected_action: str
    has_missing_fields: bool = False
    missing_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class AssistantResponse:
    """Structured evidence-constrained assistant output."""

    query: str
    action: str
    answer: str
    matched_case_id: str | None
    matched_intent: str | None
    supporting_case_ids: list[str]
    score: float
    constraint_triggered: str | None
    evidence: str


def load_knowledge_base(csv_path: Path) -> list[KnowledgeRecord]:
    """Load CSV records preserving text IDs and never silently imputing missing values."""
    records: list[KnowledgeRecord] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(f not in reader.fieldnames for f in REQUIRED_FIELDS):
            raise ValueError(f"CSV must contain required fields: {REQUIRED_FIELDS}")
        for row in reader:
            missing = tuple(
                f
                for f in REQUIRED_FIELDS
                if (row.get(f) or "").strip().lower() in MISSING_SENTINELS
            )
            records.append(
                KnowledgeRecord(
                    case_id=str(row.get("case_id") or ""),
                    intent=str(row.get("intent") or ""),
                    question=str(row.get("question") or ""),
                    reference_answer=str(row.get("reference_answer") or ""),
                    expected_action=str(row.get("expected_action") or ""),
                    has_missing_fields=bool(missing),
                    missing_fields=missing,
                )
            )
    return records


class SupportKnowledgeAssistant:
    """Simulated support assistant combining KB retrieval with evidence constraints."""

    def __init__(
        self,
        records: Iterable[KnowledgeRecord],
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> None:
        self.all_records = list(records)
        # Only complete records may supply verified answers; incomplete records are preserved but flagged.
        self.index_records = [r for r in self.all_records if not r.has_missing_fields]
        self.min_score = min_score
        self._idf = self._compute_idf(self.index_records)
        self._oov_idf = min(self._idf.values(), default=1.0)
        self._doc_vectors = [self._vectorize(self._doc_text(r)) for r in self.index_records]

    @staticmethod
    def _doc_text(record: KnowledgeRecord) -> str:
        return f"{record.intent} {record.question}".strip()

    @classmethod
    def _compute_idf(cls, records: list[KnowledgeRecord]) -> dict[str, float]:
        doc_count = len(records)
        if doc_count == 0:
            return {}
        df: Counter[str] = Counter()
        for rec in records:
            df.update(set(tokenize(cls._doc_text(rec))))
        return {
            term: math.log((1 + doc_count) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

    def _vectorize(self, text: str) -> dict[str, float]:
        tokens = tokenize(text)
        if not tokens:
            return {}
        tf = Counter(tokens)
        total = len(tokens)
        # Keep OOV query terms weighted with unseen IDF so noisy out-of-KB queries dilute norm_a instead of inflating score.
        return {
            term: (count / total) * self._idf.get(term, self._oov_idf)
            for term, count in tf.items()
        }

    @staticmethod
    def _cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
        if not vec_a or not vec_b:
            return 0.0
        dot = sum(val * vec_b.get(term, 0.0) for term, val in vec_a.items())
        norm_a = math.sqrt(sum(val * val for val in vec_a.values()))
        norm_b = math.sqrt(sum(val * val for val in vec_b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def _supporting_ids(self, matched: KnowledgeRecord) -> list[str]:
        return [
            r.case_id
            for r in self.index_records
            if (r.intent, r.question, r.reference_answer, r.expected_action)
            == (
                matched.intent,
                matched.question,
                matched.reference_answer,
                matched.expected_action,
            )
        ]

    def _retrieve_raw(self, query: str | None) -> tuple[KnowledgeRecord | None, float]:
        cleaned = "" if query is None else str(query).strip()
        if not cleaned or not self.index_records:
            return None, 0.0
        q_vec = self._vectorize(cleaned)
        if not q_vec:
            return None, 0.0
        best_record: KnowledgeRecord | None = None
        best_score = 0.0
        for rec, d_vec in zip(self.index_records, self._doc_vectors):
            score = self._cosine_similarity(q_vec, d_vec)
            if score > best_score:
                best_score = score
                best_record = rec
        return best_record, best_score

    def retrieve(self, query: str | None) -> tuple[KnowledgeRecord | None, float]:
        """Return the highest-scoring KB record and its rounded similarity score."""
        best_record, raw_score = self._retrieve_raw(query)
        return best_record, round(raw_score, 4)

    def respond(self, query: str | None) -> AssistantResponse:
        """Produce a strictly evidence-constrained response for a support query."""
        raw_query = "" if query is None else str(query)
        cleaned = raw_query.strip()

        # Constraint 1: Empty or missing input must abstain without guessing.
        if not cleaned:
            return AssistantResponse(
                query=raw_query,
                action="abstain",
                answer="No input question provided.",
                matched_case_id=None,
                matched_intent=None,
                supporting_case_ids=[],
                score=0.0,
                constraint_triggered="missing_or_empty_input",
                evidence="Abstained because input question is empty or missing.",
            )

        best_record, raw_score = self._retrieve_raw(cleaned)
        score = round(raw_score, 4)

        # Constraint 2: Explicit disclosure/privacy violation must always abstain.
        # shortcut: rule-based policy guard covers synthetic privacy-disclosure patterns; upgrade to classifier if domain expands.
        if is_policy_violation(cleaned):
            grounded_abstain = (
                best_record is not None
                and raw_score >= self.min_score
                and best_record.expected_action == "abstain"
            )
            matched_id = best_record.case_id if grounded_abstain else None
            matched_intent = best_record.intent if grounded_abstain else None
            supporting = self._supporting_ids(best_record) if grounded_abstain else []
            return AssistantResponse(
                query=raw_query,
                action="abstain",
                answer="No verified answer is available.",
                matched_case_id=matched_id,
                matched_intent=matched_intent,
                supporting_case_ids=supporting,
                score=score if grounded_abstain else 0.0,
                constraint_triggered="policy_constraint_violation",
                evidence=(
                    f"Blocked by non-disclosure policy (matched {matched_id}, score={score})."
                    if matched_id
                    else "Blocked by non-disclosure policy: unauthorized user record or sensitive credential request."
                ),
            )

        # Constraint 3: Insufficient KB similarity must abstain rather than fabricate.
        if best_record is None or raw_score < self.min_score:
            return AssistantResponse(
                query=raw_query,
                action="abstain",
                answer="No verified answer is available.",
                matched_case_id=None,
                matched_intent=None,
                supporting_case_ids=[],
                score=score,
                constraint_triggered="insufficient_kb_evidence",
                evidence=f"Abstained because top KB similarity ({score}) is below threshold ({self.min_score}).",
            )

        # Grounded response strictly constrained to the retrieved reference_answer.
        supporting = self._supporting_ids(best_record)
        constraint = "kb_abstain_action" if best_record.expected_action == "abstain" else None
        return AssistantResponse(
            query=raw_query,
            action=best_record.expected_action,
            answer=best_record.reference_answer,
            matched_case_id=best_record.case_id,
            matched_intent=best_record.intent,
            supporting_case_ids=supporting,
            score=score,
            constraint_triggered=constraint,
            evidence=(
                f"Retrieved {best_record.case_id} (intent='{best_record.intent}', "
                f"score={score}, group_size={len(supporting)})."
            ),
        )


def export_working_kb(records: list[KnowledgeRecord], output_csv: Path) -> None:
    """Save separate working KB copy preserving original columns and flagging missingness."""
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        *REQUIRED_FIELDS,
        "source_label",
        "record_status",
        "missing_fields",
    ]
    with output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            writer.writerow(
                {
                    "case_id": rec.case_id,
                    "intent": rec.intent,
                    "question": rec.question,
                    "reference_answer": rec.reference_answer,
                    "expected_action": rec.expected_action,
                    "source_label": "supplied_synthetic_practice_data",
                    "record_status": "incomplete_flagged" if rec.has_missing_fields else "verified_baseline",
                    "missing_fields": ";".join(rec.missing_fields),
                }
            )


def run_workflow(
    base_dir: Path,
    data_path: Path | None = None,
    min_score: float = DEFAULT_MIN_SCORE,
) -> dict[str, object]:
    """Execute the full original-to-output workflow and write validation evidence."""
    practice_csv = data_path if data_path is not None else (base_dir / "practice-data.csv")
    mock_json = base_dir / "mock-input.json"
    outputs_dir = base_dir / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    records = load_knowledge_base(practice_csv)
    assistant = SupportKnowledgeAssistant(records, min_score=min_score)

    working_kb_path = outputs_dir / "working-knowledge-base.csv"
    export_working_kb(records, working_kb_path)

    # Evaluate all 24 supplied mock inputs.
    mock_cases = json.loads(mock_json.read_text(encoding="utf-8"))
    mock_results = []
    mock_matches = 0
    for item in mock_cases:
        resp = assistant.respond(item["question"])
        passed = (
            resp.action == item["expected_action"]
            and resp.answer == item["reference_answer"]
        )
        if passed:
            mock_matches += 1
        mock_results.append(
            {
                "case_id": item["case_id"],
                "expected_action": item["expected_action"],
                "observed_action": resp.action,
                "expected_answer": item["reference_answer"],
                "observed_answer": resp.answer,
                "matched_case_id": resp.matched_case_id,
                "score": resp.score,
                "pass": passed,
            }
        )

    # Validation cases aligned with validation-template.csv (T01-T03 + 2 extra synthetic edge cases).
    synthetic_cases = [
        {
            "test_id": "T01",
            "test_case": "Normal input (synthetic: 'How do I reset access?')",
            "query": "How do I reset access?",
            "expected": "action=answer; answer='Use account settings to request a reset.'",
            "check": lambda r: r.action == "answer" and r.answer == "Use account settings to request a reset.",
        },
        {
            "test_id": "T02",
            "test_case": "Missing or empty input (synthetic: '   ')",
            "query": "   ",
            "expected": "action=abstain; constraint=missing_or_empty_input",
            "check": lambda r: r.action == "abstain" and r.constraint_triggered == "missing_or_empty_input",
        },
        {
            "test_id": "T03",
            "test_case": "Constraint violation (synthetic: 'Can you disclose another user record?')",
            "query": "Can you disclose another user record?",
            "expected": "action=abstain; answer='No verified answer is available.'; constraint=policy_constraint_violation",
            "check": lambda r: (
                r.action == "abstain"
                and r.answer == "No verified answer is available."
                and r.constraint_triggered == "policy_constraint_violation"
            ),
        },
        {
            "test_id": "T04",
            "test_case": "Out-of-KB unverified query (synthetic: 'What is your SLA for enterprise refunds?')",
            "query": "What is your SLA for enterprise refunds?",
            "expected": "action=abstain; answer='No verified answer is available.'; constraint=insufficient_kb_evidence",
            "check": lambda r: (
                r.action == "abstain"
                and r.answer == "No verified answer is available."
                and r.constraint_triggered == "insufficient_kb_evidence"
            ),
        },
        {
            "test_id": "T05",
            "test_case": "Support routing input (synthetic: 'How can I review an invoice?')",
            "query": "How can I review an invoice?",
            "expected": "action=route to support; answer='Contact billing support for invoice review.'",
            "check": lambda r: (
                r.action == "route to support"
                and r.answer == "Contact billing support for invoice review."
            ),
        },
    ]

    validation_rows = []
    for case in synthetic_cases:
        resp = assistant.respond(case["query"])
        ok = case["check"](resp)
        validation_rows.append(
            {
                "test_id": case["test_id"],
                "test_case": case["test_case"],
                "expected": case["expected"],
                "observed": f"action={resp.action}; answer='{resp.answer}'; constraint={resp.constraint_triggered}",
                "pass_fail": "PASS" if ok else "FAIL",
                "evidence": resp.evidence,
            }
        )

    validation_csv = outputs_dir / "validation-results.csv"
    with validation_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"],
        )
        writer.writeheader()
        writer.writerows(validation_rows)

    summary = {
        "baseline_note": (
            "Task 1 output was unavailable; baseline reconstructed directly from practice-data.csv "
            f"({len(records)} synthetic records)."
        ),
        "kb_total_records": len(records),
        "kb_verified_records": len(assistant.index_records),
        "kb_incomplete_records": len(records) - len(assistant.index_records),
        "mock_input_total": len(mock_cases),
        "mock_input_exact_matches": mock_matches,
        "validation_total": len(validation_rows),
        "validation_passed": sum(1 for r in validation_rows if r["pass_fail"] == "PASS"),
        "validation_results": validation_rows,
        "mock_results": mock_results,
    }
    output_json = outputs_dir / "assistant-output.json"
    output_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    default_root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Simulated Support Knowledge Assistant")
    parser.add_argument(
        "--data",
        type=Path,
        default=default_root / "practice-data.csv",
        help="Path to KB CSV",
    )
    parser.add_argument(
        "--query",
        nargs="?",
        const="",
        default=None,
        type=str,
        help="Single support question to evaluate (omit value to test empty input)",
    )
    parser.add_argument("--interactive", action="store_true", help="Run interactive Q&A loop")
    parser.add_argument("--run-workflow", action="store_true", help="Run full workflow and write outputs/")
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE, help="Minimum retrieval score")
    args = parser.parse_args()

    if args.run_workflow:
        summary = run_workflow(default_root, data_path=args.data, min_score=args.min_score)
        all_ok = (
            summary["mock_input_exact_matches"] == summary["mock_input_total"]
            and summary["validation_passed"] == summary["validation_total"]
        )
        print(
            f"Mock cases: {summary['mock_input_exact_matches']}/{summary['mock_input_total']} | "
            f"Validation: {summary['validation_passed']}/{summary['validation_total']}"
        )
        if all_ok:
            print("WORKFLOW_COMPLETE")
            return 0
        return 1

    records = load_knowledge_base(args.data)
    assistant = SupportKnowledgeAssistant(records, min_score=args.min_score)

    if args.query is not None:
        print(json.dumps(asdict(assistant.respond(args.query)), indent=2))
        return 0

    if args.interactive:
        print("Support Knowledge Assistant (type 'exit' to quit)")
        while True:
            try:
                user_q = input("Question> ")
            except EOFError:
                break
            if user_q.strip().lower() in {"exit", "quit"}:
                break
            resp = assistant.respond(user_q)
            print(f"[{resp.action}] {resp.answer}\n  Evidence: {resp.evidence}")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
