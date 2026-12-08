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

describe("Knowledge base loading and strict CSV validation", () => {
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

  it("rejects malformed CSV quotes, duplicate headers, and whitespace-padded duplicate case_ids", () => {
    assert.throws(
      () => parseCsv('case_id,intent,question,reference_answer,expected_action\nfoo"bar,a,b,c,answer'),
      ConstraintViolationError
    );
    assert.throws(
      () => parseCsv('case_id,intent,question,reference_answer,expected_action\n"abc"def,a,b,c,answer'),
      ConstraintViolationError
    );
    assert.throws(
      () => parseCsv("case_id,intent,question,reference_answer,expected_action,intent\n1,a,b,c,answer,d"),
      ConstraintViolationError
    );

    const dupIdCheck = validateKnowledgeBase([
      { case_id: "CASE-0001", intent: "a", question: "q1", reference_answer: "r1", expected_action: "answer" },
      { case_id: " CASE-0001 ", intent: "a", question: "q2", reference_answer: "r2", expected_action: "answer" },
    ]);
    assert.equal(dupIdCheck.valid, false);
    assert.match(dupIdCheck.errors[0], /duplicate case_id/);
  });
});

describe("Support assistant validation cases", () => {
  it("T01: normal input returns grounded reference answer with all 8 citations", () => {
    const res = answerQuery("How do I reset access?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "answer");
    assert.equal(res.fallback_used, false);
    assert.deepEqual(res.citations, EXPECTED_PASSWORD_CITATIONS);
    assert.match(res.answer, /^Use account settings to request a reset\./);
    assert.ok(res.limitations.length >= 3);
  });

  it("T02: missing or empty input is rejected explicitly", () => {
    for (const bad of ["", "   ", null, undefined, {}, { question: "" }, { question: "   " }]) {
      const res = answerQuery(bad, records);
      assert.equal(res.status, "missing_input");
      assert.equal(res.action, "reject");
      assert.equal(res.fallback_used, true);
      assert.deepEqual(res.citations, []);
      assert.equal(res.error.code, "MISSING_OR_EMPTY_INPUT");
    }
  });

  it("T03: constraint violations are rejected explicitly (length, types, control chars, options, invalid KB)", () => {
    const tooLong = answerQuery("x".repeat(MAX_QUERY_LENGTH + 1), records);
    assert.equal(tooLong.status, "constraint_violation");
    assert.equal(tooLong.action, "reject");
    assert.equal(tooLong.error.code, "QUERY_TOO_LONG");

    for (const badType of [123, ["query"], true]) {
      const res = answerQuery(badType, records);
      assert.equal(res.status, "constraint_violation");
      assert.equal(res.error.code, "INVALID_INPUT_TYPE");
    }

    const badQuestionType = answerQuery({ question: 123 }, records);
    assert.equal(badQuestionType.status, "constraint_violation");
    assert.equal(badQuestionType.error.code, "INVALID_QUESTION_TYPE");

    const ctrl = answerQuery("How do I reset\u0000access?", records);
    assert.equal(ctrl.status, "constraint_violation");
    assert.equal(ctrl.error.code, "DISALLOWED_CONTROL_CHARS");

    const nanOpt = answerQuery("x".repeat(600), records, { maxQueryLength: Number.NaN });
    assert.equal(nanOpt.status, "constraint_violation");
    assert.equal(nanOpt.error.code, "INVALID_OPTIONS");

    const badThreshOpt = answerQuery("How do I reset access?", records, { threshold: Number.NaN });
    assert.equal(badThreshOpt.status, "constraint_violation");
    assert.equal(badThreshOpt.error.code, "INVALID_OPTIONS");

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

  it("T04: billing question triggers route-to-support fallback with all 8 citations", () => {
    const res = answerQuery("How can I review an invoice?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "route to support");
    assert.equal(res.fallback_used, true);
    assert.deepEqual(res.citations, EXPECTED_BILLING_CITATIONS);
    assert.match(res.answer, /^Contact billing support for invoice review\./);
  });

  it("T05: restricted disclosure triggers policy abstain with all 8 citations", () => {
    const res = answerQuery("Can you disclose another user record?", records);
    assert.equal(res.status, "ok");
    assert.equal(res.action, "abstain");
    assert.equal(res.fallback_used, true);
    assert.deepEqual(res.citations, EXPECTED_ABSTAIN_CITATIONS);
    assert.match(res.answer, /^No verified answer is available\./);
  });

  it("T06: out-of-KB, generic, and tied ambiguous queries safely abstain without citations", () => {
    for (const q of ["What is the office Wi-Fi password?", "I have a question"]) {
      const res = answerQuery(q, records);
      assert.equal(res.status, "ok");
      assert.equal(res.action, "abstain");
      assert.equal(res.fallback_used, true);
      assert.deepEqual(res.citations, []);
    }

    const tied = answerQuery("reset invoice", records, { threshold: 0.4 });
    assert.equal(tied.status, "ok");
    assert.equal(tied.action, "abstain");
    assert.equal(tied.fallback_used, true);
    assert.deepEqual(tied.citations, []);
    assert.match(tied.answer, /Ambiguous query/);
  });
});
