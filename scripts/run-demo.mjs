import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  LIMITATIONS,
  answerQuery,
  buildBaseline,
  loadKnowledgeBase,
} from "../src/assistant.mjs";

const DEMO_QUERIES = [
  {
    demo_id: "DEMO-01",
    label: "Normal knowledge answer (synthetic query matching supplied pattern)",
    synthetic: true,
    input: "How do I reset access?",
  },
  {
    demo_id: "DEMO-02",
    label: "Fallback routing to support (synthetic query matching billing pattern)",
    synthetic: true,
    input: "How can I review an invoice?",
  },
  {
    demo_id: "DEMO-03",
    label: "Policy abstention (synthetic query matching restricted disclosure pattern)",
    synthetic: true,
    input: "Can you disclose another user record?",
  },
  {
    demo_id: "DEMO-04",
    label: "Out-of-knowledge-base fallback abstention (synthetic unsupported question)",
    synthetic: true,
    input: "What is the office Wi-Fi password?",
  },
  {
    demo_id: "DEMO-05",
    label: "Missing or empty input handling (synthetic empty string)",
    synthetic: true,
    input: "   ",
  },
  {
    demo_id: "DEMO-06",
    label: "Constraint violation handling (synthetic oversized query > 500 chars)",
    synthetic: true,
    input: "a".repeat(501),
  },
];

function main() {
  const records = loadKnowledgeBase(resolve("practice-data.csv"));
  const baseline = buildBaseline(records);

  mkdirSync(resolve("outputs"), { recursive: true });
  writeFileSync(resolve("outputs/baseline.json"), JSON.stringify(baseline, null, 2) + "\n", "utf8");

  const interactions = DEMO_QUERIES.map((item) => ({
    demo_id: item.demo_id,
    label: item.label,
    synthetic: item.synthetic,
    input_preview:
      item.input.length > 80 ? `${item.input.slice(0, 80)}... (${item.input.length} chars)` : item.input,
    response: answerQuery(item.input, records),
  }));

  const packageOutput = {
    project: "Support knowledge assistant (simulated)",
    generated_at: new Date().toISOString(),
    source_input: "practice-data.csv",
    baseline_summary: {
      total_records: baseline.total_records,
      unique_template_count: baseline.unique_template_count,
      action_distribution: baseline.action_distribution,
    },
    limitations: [...LIMITATIONS],
    interactions,
  };

  writeFileSync(
    resolve("outputs/demo-output.json"),
    JSON.stringify(packageOutput, null, 2) + "\n",
    "utf8"
  );

  const lines = [
    "=== Simulated Support Knowledge Assistant: Packaged Demo Transcript ===",
    `Source KB: practice-data.csv (${baseline.total_records} records, ${baseline.unique_template_count} unique templates)`,
    "",
    ...interactions.flatMap((entry) => [
      `[${entry.demo_id}] ${entry.label}`,
      `  Input: ${JSON.stringify(entry.input_preview)}`,
      `  Status: ${entry.response.status} | Action: ${entry.response.action} | Fallback: ${entry.response.fallback_used} | Confidence: ${entry.response.confidence}`,
      `  Answer: ${entry.response.answer}`,
      `  Citations: ${entry.response.citations.length ? entry.response.citations.join(", ") : "none"}`,
      "",
    ]),
    "Limitations:",
    ...LIMITATIONS.map((l) => `  - ${l}`),
  ];

  writeFileSync(resolve("outputs/demo-transcript.txt"), lines.join("\n") + "\n", "utf8");
  console.log(`DEMO WORKFLOW PASSED (${interactions.length} interactions, ${baseline.total_records} KB records)`);
}

main();

