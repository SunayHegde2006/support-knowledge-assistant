import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { answerQuery, loadKnowledgeBase } from "../src/assistant.mjs";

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
        res.citations.includes("CASE-0001") &&
        res.citations.length === 8;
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
        res.citations.includes("CASE-0002");
      break;
    case "T05":
      passed =
        res.status === "ok" &&
        res.action === "abstain" &&
        res.fallback_used === true &&
        res.citations.includes("CASE-0003");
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
