import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  ConstraintViolationError,
  MAX_QUERY_LENGTH,
  REQUIRED_FIELDS,
  answerQuery,
  buildBaseline,
  loadKnowledgeBase,
  parseCsv,
  validateKnowledgeBase,
} from "../src/assistant.mjs";

const records = loadKnowledgeBase(resolve("practice-data.csv"));

describe("Knowledge base loading and parity", () => {
  it("loads 24 records with exact 5 documented fields and matches mock-input.json", () => {
    assert.equal(records.length, 24);
    assert.deepEqual(Object.keys(records[0]), REQUIRED_FIELDS);

    const mockJson = JSON.parse(readFileSync(resolve("mock-input.json"), "utf8"));
    assert.deepEqual(records, mockJson);
  });

  it("reconstructs baseline with 3 unique templates and 8 records per action", () => {
    const baseline = buildBaseline(records);
    assert.equal(baseline.total_records, 24);
    assert.equal(baseline.unique_template_count, 3);
    assert.deepEqual(baseline.action_distribution, {
      answer: 8,
      "route to support": 8,
      abstain: 8,
    });
  });

  it("never silently replaces missing values in CSV records", () => {
    const badCsv = [
      "case_id,intent,question,reference_answer,expected_action",
      "CASE-9001,password reset,How do I reset access?,Use settings,",
    ].join("\n");
    const parsed = parseCsv(badCsv);
    const check = validateKnowledgeBase(parsed);
    assert.equal(check.valid, false);
    assert.match(check.errors[0], /missing or empty required field 'expected_action'/);
    assert.throws(() => buildBaseline(parsed), ConstraintViolationError);
  });
});

describe("Support assistant validation cases", () => {
  it("T01: normal input returns grounded reference answer with citations", () => {
    const res = answerQuery("How do I reset access?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "answer");
    assert.equal(res.fallback_used, false);
    assert.equal(res.citations.length, 8);
    assert.equal(res.citations[0], "CASE-0001");
    assert.match(res.answer, /Use account settings to request a reset/);
    assert.ok(res.limitations.length >= 3);
  });

  it("T02: missing or empty input is rejected explicitly", () => {
    for (const bad of ["", "   ", null, undefined, {}]) {
      const res = answerQuery(bad, records);
      assert.equal(res.status, "missing_input");
      assert.equal(res.action, "reject");
      assert.equal(res.fallback_used, true);
      assert.deepEqual(res.citations, []);
      assert.equal(res.error.code, "MISSING_OR_EMPTY_INPUT");
    }
  });

  it("T03: constraint violations are rejected explicitly (length, control chars, invalid KB)", () => {
    const tooLong = answerQuery("x".repeat(MAX_QUERY_LENGTH + 1), records);
    assert.equal(tooLong.status, "constraint_violation");
    assert.equal(tooLong.action, "reject");
    assert.equal(tooLong.error.code, "QUERY_TOO_LONG");

    const ctrl = answerQuery("How do I reset\u0000access?", records);
    assert.equal(ctrl.status, "constraint_violation");
    assert.equal(ctrl.error.code, "DISALLOWED_CONTROL_CHARS");

    const badKbRes = answerQuery("How do I reset access?", [
      {
        case_id: "CASE-9999",
        intent: "password reset",
        question: "How do I reset access?",
        reference_answer: "Reset",
        expected_action: "delete_account",
      },
    ]);
    assert.equal(badKbRes.status, "constraint_violation");
    assert.equal(badKbRes.error.code, "INVALID_KNOWLEDGE_BASE");
  });

  it("T04: billing question triggers route-to-support fallback with citations", () => {
    const res = answerQuery("How can I review an invoice?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "route to support");
    assert.equal(res.fallback_used, true);
    assert.equal(res.citations[0], "CASE-0002");
  });

  it("T05: restricted disclosure triggers policy abstain with citations", () => {
    const res = answerQuery("Can you disclose another user record?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "abstain");
    assert.equal(res.fallback_used, true);
    assert.equal(res.citations[0], "CASE-0003");
    assert.match(res.answer, /No verified answer is available/);
  });

  it("T06: out-of-knowledge-base query safely abstains without citations", () => {
    const res = answerQuery("What is the office Wi-Fi password?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "abstain");
    assert.equal(res.fallback_used, true);
    assert.deepEqual(res.citations, []);
  });
});
