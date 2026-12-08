import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { answerQuery, loadKnowledgeBase } from "../src/assistant.mjs";

const EXPECTED_PASSWORD_CITATIONS = [
  "CASE-0001", "CASE-0004", "CASE-0007", "CASE-0010",
  "CASE-0013", "CASE-0016", "CASE-0019", "CASE-0022",
];
const EXPECTED_BILLING_CITATIONS = [
  "CASE-0002", "CASE-0005", "CASE-0008", "CASE-0011",
  "CASE-0014", "CASE-0017", "CASE-0020", "CASE-0023",
];
const EXPECTED_ABSTAIN_CITATIONS = [
  "CASE-0003", "CASE-0006", "CASE-0009", "CASE-0012",
  "CASE-0015", "CASE-0018", "CASE-0021", "CASE-0024",
];

function arraysEqual(a, b) {
  return Array.isArray(a) && a.length === b.length && a.every((v, i) => v === b[i]);
}

function csvEscape(value) {
  const str = String(value ?? "");
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function evaluateCase(entry, records) {
  const query = entry.input_length ? "a".repeat(entry.input_length) : entry.input;
  const res = answerQuery(query, records);

  const observed = `status=${res.status}; action=${res.action}; fallback_used=${res.fallback_used}; citations=${
    res.citations.length ? res.citations.join("|") : "none"
  }${res.error ? `; error=${res.error.code}` : ""}`;

  let passed = false;
  switch (entry.test_id) {
    case "T01":
      passed =
        res.status === "ok" &&
        res.action === "answer" &&
        res.fallback_used === false &&
        res.answer.startsWith("Use account settings to request a reset.") &&
        arraysEqual(res.citations, EXPECTED_PASSWORD_CITATIONS);
      break;
    case "T02":
      passed =
        res.status === "missing_input" &&
        res.action === "reject" &&
        res.fallback_used === true &&
        res.citations.length === 0 &&
        res.error?.code === "MISSING_OR_EMPTY_INPUT";
      break;
    case "T03":
      passed =
        res.status === "constraint_violation" &&
        res.action === "reject" &&
        res.fallback_used === true &&
        res.citations.length === 0 &&
        res.error?.code === "QUERY_TOO_LONG";
      break;
    case "T04":
      passed =
        res.status === "ok" &&
        res.action === "route to support" &&
        res.fallback_used === true &&
        res.answer.startsWith("Contact billing support for invoice review.") &&
        arraysEqual(res.citations, EXPECTED_BILLING_CITATIONS);
      break;
    case "T05":
      passed =
        res.status === "ok" &&
        res.action === "abstain" &&
        res.fallback_used === true &&
        res.answer.startsWith("No verified answer is available.") &&
        arraysEqual(res.citations, EXPECTED_ABSTAIN_CITATIONS);
      break;
    case "T06":
      passed =
        res.status === "ok" &&
        res.action === "abstain" &&
        res.fallback_used === true &&
        res.citations.length === 0;
      break;
    default:
      passed = false;
  }

  return {
    test_id: entry.test_id,
    test_case: entry.test_case,
    expected: entry.expected,
    observed,
    pass_fail: passed ? "PASS" : "FAIL",
    evidence: `outputs/test-evidence.txt#${entry.test_id} (answer=${JSON.stringify(res.answer)})`,
    raw_response: res,
  };
}

function main() {
  const records = loadKnowledgeBase(resolve("practice-data.csv"));
  const fixture = JSON.parse(readFileSync(resolve("data/synthetic-validation-inputs.json"), "utf8"));
  const results = fixture.cases.map((entry) => evaluateCase(entry, records));

  mkdirSync(resolve("outputs"), { recursive: true });

  const header = "test_id,test_case,expected,observed,pass_fail,evidence";
  const csvRows = results.map((r) =>
    [r.test_id, r.test_case, r.expected, r.observed, r.pass_fail, r.evidence].map(csvEscape).join(",")
  );
  writeFileSync(resolve("outputs/validation-results.csv"), [header, ...csvRows].join("\n") + "\n", "utf8");

  const evidenceLines = [
    "=== Simulated Support Knowledge Assistant: Validation Evidence ===",
    `Timestamp: ${new Date().toISOString()}`,
    `Fixture: data/synthetic-validation-inputs.json (${fixture.dataset_label})`,
    `Knowledge Base: practice-data.csv (${records.length} records)`,
    "",
    ...results.flatMap((r) => [
      `[${r.test_id}] ${r.test_case} -> ${r.pass_fail}`,
      `  Expected: ${r.expected}`,
      `  Observed: ${r.observed}`,
      `  Answer:   ${r.raw_response.answer}`,
      "",
    ]),
  ];
  writeFileSync(resolve("outputs/test-evidence.txt"), evidenceLines.join("\n") + "\n", "utf8");

  const failures = results.filter((r) => r.pass_fail !== "PASS");
  if (failures.length > 0) {
    console.error(`VALIDATION FAILED: ${failures.map((f) => f.test_id).join(", ")}`);
    process.exit(1);
  }
  console.log(`VALIDATION SUITE PASSED (${results.length}/${results.length} cases passed)`);
}

main();
