import { readFileSync } from "node:fs";
import { basename, resolve } from "node:path";
import { pathToFileURL } from "node:url";

export const REQUIRED_FIELDS = Object.freeze([
  "case_id",
  "intent",
  "question",
  "reference_answer",
  "expected_action",
]);

export const ALLOWED_ACTIONS = new Set([
  "answer",
  "route to support",
  "abstain",
]);

export const MAX_QUERY_LENGTH = 500;
export const QUESTION_MATCH_THRESHOLD = 0.55;
export const INTENT_MATCH_THRESHOLD = 0.67;

const STOPWORDS = new Set([
  "a", "an", "and", "are", "can", "do", "for", "how", "i", "in", "is", "of",
  "on", "or", "the", "to", "what", "where", "who", "you",
]);

const CONTROL_CHAR_RE = /[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/;
const FORBIDDEN_KEYS = new Set(["__proto__", "constructor", "prototype"]);

export class ConstraintViolationError extends Error {
  constructor(message, details = []) {
    super(message);
    this.name = "ConstraintViolationError";
    this.details = details;
  }
}

export function buildLimitations(records = [], source = "practice-data.csv") {
  const uniqueTemplates = new Set(
    Array.isArray(records)
      ? records.map((r) => [r?.intent, r?.question, r?.reference_answer, r?.expected_action].join("\0"))
      : []
  ).size;
  const count = Array.isArray(records) ? records.length : 0;
  return [
    `Simulated knowledge base: loaded ${count} synthetic record(s) representing ${uniqueTemplates} distinct template(s) from ${source}.`,
    "Deterministic lexical matching: uses normalized exact match and token-overlap scoring without LLM inference or semantic embeddings.",
    "Local sandbox only: cannot access live user accounts, billing systems, or external support ticketing APIs.",
  ];
}

export const LIMITATIONS = Object.freeze(buildLimitations(new Array(24).fill(null).map((_, i) => ({ intent: i % 3 })), "practice-data.csv"));

/** Parse strict RFC-4180-style CSV text into row objects without silently filling missing values. */
export function parseCsv(text) {
  if (typeof text !== "string" || text.trim().length === 0) {
    throw new ConstraintViolationError("CSV content is empty.");
  }

  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  let justClosedQuote = false;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
          justClosedQuote = true;
        }
      } else {
        field += ch;
      }
      continue;
    }

    if (justClosedQuote) {
      if (ch === ",") {
        row.push(field);
        field = "";
        justClosedQuote = false;
      } else if (ch === "\r") {
        if (text[i + 1] === "\n") i++;
        row.push(field);
        rows.push(row);
        row = [];
        field = "";
        justClosedQuote = false;
      } else if (ch === "\n") {
        row.push(field);
        rows.push(row);
        row = [];
        field = "";
        justClosedQuote = false;
      } else {
        throw new ConstraintViolationError("Unexpected characters after closing quote in CSV field.");
      }
      continue;
    }

    if (ch === '"') {
      if (field.length > 0) {
        throw new ConstraintViolationError("Unexpected quote inside unquoted CSV field.");
      }
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\r") {
      if (text[i + 1] === "\n") i++;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += ch;
    }
  }

  if (inQuotes) {
    throw new ConstraintViolationError("Unterminated quoted field in CSV.");
  }
  if (justClosedQuote || field.length > 0 || row.length > 0) {
    row.push(field);
    rows.push(row);
  }

  if (rows.length < 2) {
    throw new ConstraintViolationError("CSV must contain a header row and at least one data row.");
  }

  const headers = rows[0].map((h) => h.trim());
  const seenHeaders = new Set();
  for (const h of headers) {
    if (FORBIDDEN_KEYS.has(h)) {
      throw new ConstraintViolationError(`Disallowed CSV header name: '${h}'.`);
    }
    if (seenHeaders.has(h)) {
      throw new ConstraintViolationError(`Duplicate CSV header: '${h}'.`);
    }
    seenHeaders.add(h);
  }

  const missingHeaders = REQUIRED_FIELDS.filter((f) => !seenHeaders.has(f));
  if (missingHeaders.length > 0) {
    throw new ConstraintViolationError(
      `Missing required CSV columns: ${missingHeaders.join(", ")}`,
      missingHeaders
    );
  }

  const records = [];
  for (let r = 1; r < rows.length; r++) {
    const values = rows[r];
    if (values.length !== headers.length) {
      throw new ConstraintViolationError(
        `Row ${r + 1} has ${values.length} columns, expected ${headers.length}.`
      );
    }
    const obj = {};
    for (let c = 0; c < headers.length; c++) {
      Object.defineProperty(obj, headers[c], {
        value: values[c],
        enumerable: true,
        writable: true,
        configurable: true,
      });
    }
    records.push(obj);
  }

  return records;
}

/** Validate records strictly against data-dictionary.csv constraints without mutating values. */
export function validateKnowledgeBase(records) {
  const errors = [];
  if (!Array.isArray(records) || records.length === 0) {
    errors.push("Knowledge base must be a non-empty array of records.");
    return { valid: false, errors };
  }

  const seenCaseIds = new Set();
  records.forEach((rec, index) => {
    const rowLabel = `row ${index + 1}`;
    if (!rec || typeof rec !== "object" || Array.isArray(rec)) {
      errors.push(`${rowLabel}: record must be an object.`);
      return;
    }

    for (const field of REQUIRED_FIELDS) {
      const value = rec[field];
      if (typeof value !== "string" || value.trim().length === 0) {
        errors.push(`${rowLabel}: missing or empty required field '${field}'.`);
      }
    }

    if (typeof rec.case_id === "string" && rec.case_id.trim().length > 0) {
      const normalizedId = rec.case_id.trim();
      if (seenCaseIds.has(normalizedId)) {
        errors.push(`${rowLabel}: duplicate case_id '${normalizedId}'.`);
      }
      seenCaseIds.add(normalizedId);
    }

    if (
      typeof rec.expected_action === "string" &&
      rec.expected_action.trim().length > 0 &&
      !ALLOWED_ACTIONS.has(rec.expected_action.trim())
    ) {
      errors.push(
        `${rowLabel}: invalid expected_action '${rec.expected_action}'. Allowed: ${[...ALLOWED_ACTIONS].join(", ")}.`
      );
    }
  });

  return { valid: errors.length === 0, errors };
}

/** Load and strictly validate the supplied knowledge base CSV file. */
export function loadKnowledgeBase(csvPath = "practice-data.csv") {
  const resolved = resolve(csvPath);
  const raw = readFileSync(resolved, "utf8");
  const records = parseCsv(raw);
  const check = validateKnowledgeBase(records);
  if (!check.valid) {
    throw new ConstraintViolationError(
      `Knowledge base validation failed: ${check.errors.join("; ")}`,
      check.errors
    );
  }
  return records;
}

function templateKey(rec) {
  return [
    rec.intent.trim(),
    rec.question.trim(),
    rec.reference_answer.trim(),
    rec.expected_action.trim(),
  ].join("\0");
}

/** Reconstruct a deduplicated baseline summary from the supplied practice records. */
export function buildBaseline(records, source = "practice-data.csv") {
  const check = validateKnowledgeBase(records);
  if (!check.valid) {
    throw new ConstraintViolationError(
      `Cannot build baseline from invalid records: ${check.errors.join("; ")}`,
      check.errors
    );
  }

  const groups = new Map();
  const actionDistribution = {};

  for (const rec of records) {
    const action = rec.expected_action.trim();
    actionDistribution[action] = (actionDistribution[action] || 0) + 1;
    const key = templateKey(rec);
    if (!groups.has(key)) {
      groups.set(key, {
        intent: rec.intent.trim(),
        question: rec.question.trim(),
        reference_answer: rec.reference_answer.trim(),
        expected_action: action,
        count: 0,
        case_ids: [],
      });
    }
    const entry = groups.get(key);
    entry.count++;
    entry.case_ids.push(rec.case_id.trim());
  }

  return {
    source,
    synthetic: true,
    total_records: records.length,
    required_fields: [...REQUIRED_FIELDS],
    unique_template_count: groups.size,
    action_distribution: actionDistribution,
    templates: [...groups.values()],
  };
}

function normalize(text) {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function tokenize(text) {
  const norm = normalize(text);
  if (!norm) return [];
  const all = norm.split(" ");
  const meaningful = all.filter((t) => !STOPWORDS.has(t));
  return meaningful.length > 0 ? meaningful : all;
}

function overlapScore(queryText, targetText) {
  const normQ = normalize(queryText);
  const normT = normalize(targetText);
  if (!normQ || !normT) return 0;
  if (normQ === normT) return 1;

  const qTokens = new Set(tokenize(queryText));
  const tTokens = new Set(tokenize(targetText));
  if (qTokens.size === 0 || tTokens.size === 0) return 0;

  let hits = 0;
  for (const token of qTokens) {
    if (tTokens.has(token)) hits++;
  }
  return (2 * hits) / (qTokens.size + tTokens.size);
}

function buildErrorResponse(status, action, code, message, answer, limitations) {
  return {
    status,
    action,
    answer,
    citations: [],
    matched_intent: null,
    confidence: 0,
    fallback_used: true,
    limitations,
    error: { code, message },
  };
}

function validateOptions(options) {
  if (options === undefined || options === null) return { maxQueryLength: MAX_QUERY_LENGTH };
  if (typeof options !== "object" || Array.isArray(options)) {
    return { error: "Options must be a plain object." };
  }
  let maxQueryLength = MAX_QUERY_LENGTH;
  if (options.maxQueryLength !== undefined) {
    if (!Number.isInteger(options.maxQueryLength) || options.maxQueryLength <= 0) {
      return { error: "'options.maxQueryLength' must be a positive integer." };
    }
    maxQueryLength = options.maxQueryLength;
  }

  let questionThreshold = QUESTION_MATCH_THRESHOLD;
  let intentThreshold = INTENT_MATCH_THRESHOLD;
  if (options.threshold !== undefined) {
    if (
      typeof options.threshold !== "number" ||
      !Number.isFinite(options.threshold) ||
      options.threshold <= 0 ||
      options.threshold > 1
    ) {
      return { error: "'options.threshold' must be a finite number in (0, 1]." };
    }
    questionThreshold = options.threshold;
    intentThreshold = options.threshold;
  }

  const source = typeof options.source === "string" && options.source.trim() ? options.source.trim() : "practice-data.csv";
  return { maxQueryLength, questionThreshold, intentThreshold, source };
}

/** Answer a support question strictly from validated supplied records, citing case_ids and applying fallbacks. */
export function answerQuery(input, records, options = {}) {
  const sourceLabel =
    options && typeof options === "object" && typeof options.source === "string" && options.source.trim()
      ? options.source.trim()
      : "practice-data.csv";
  const limitations = buildLimitations(Array.isArray(records) ? records : [], sourceLabel);

  const kbCheck = validateKnowledgeBase(records);
  if (!kbCheck.valid) {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "INVALID_KNOWLEDGE_BASE",
      kbCheck.errors.join("; "),
      `Constraint violation: knowledge base failed validation (${kbCheck.errors[0]}).`,
      limitations
    );
  }

  const optCheck = validateOptions(options);
  if (optCheck.error) {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "INVALID_OPTIONS",
      optCheck.error,
      `Constraint violation: ${optCheck.error}`,
      limitations
    );
  }

  if (input === null || input === undefined) {
    return buildErrorResponse(
      "missing_input",
      "reject",
      "MISSING_OR_EMPTY_INPUT",
      "Input is null or undefined.",
      "Missing or empty input: please supply a support question.",
      limitations
    );
  }

  let question;
  if (typeof input === "string") {
    question = input;
  } else if (typeof input === "object" && !Array.isArray(input)) {
    if (!Object.hasOwn(input, "question") || input.question === null || input.question === undefined) {
      return buildErrorResponse(
        "missing_input",
        "reject",
        "MISSING_OR_EMPTY_INPUT",
        "Input object is missing the 'question' field.",
        "Missing or empty input: 'question' field is required.",
        limitations
      );
    }
    question = input.question;
  } else {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "INVALID_INPUT_TYPE",
      "Input must be a string or an object containing a string 'question' field.",
      "Constraint violation: input must be a string or { question: string }.",
      limitations
    );
  }

  if (typeof question !== "string") {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "INVALID_QUESTION_TYPE",
      `'question' must be a string, received ${typeof question}.`,
      "Constraint violation: 'question' must be a text string.",
      limitations
    );
  }

  if (question.trim().length === 0) {
    return buildErrorResponse(
      "missing_input",
      "reject",
      "MISSING_OR_EMPTY_INPUT",
      "Question is empty or whitespace-only.",
      "Missing or empty input: please supply a non-empty support question.",
      limitations
    );
  }

  if (question.length > optCheck.maxQueryLength) {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "QUERY_TOO_LONG",
      `Question length ${question.length} exceeds limit of ${optCheck.maxQueryLength} characters.`,
      `Constraint violation: question exceeds maximum allowed length of ${optCheck.maxQueryLength} characters.`,
      limitations
    );
  }

  if (CONTROL_CHAR_RE.test(question)) {
    return buildErrorResponse(
      "constraint_violation",
      "reject",
      "DISALLOWED_CONTROL_CHARS",
      "Question contains disallowed control characters.",
      "Constraint violation: question contains disallowed control characters.",
      limitations
    );
  }

  const templateScores = new Map();
  let topObservedScore = 0;

  for (const rec of records) {
    const qScore = overlapScore(question, rec.question);
    const iScore = overlapScore(question, rec.intent);
    const rawBest = Math.max(qScore, iScore);
    if (rawBest > topObservedScore) topObservedScore = rawBest;

    const passes = qScore >= optCheck.questionThreshold || iScore >= optCheck.intentThreshold;
    if (!passes) continue;

    const key = templateKey(rec);
    const prev = templateScores.get(key);
    if (!prev || rawBest > prev.score) {
      templateScores.set(key, { key, score: rawBest, record: rec });
    }
  }

  if (templateScores.size === 0) {
    return {
      status: "ok",
      action: "abstain",
      answer: "No verified answer is available in the supplied knowledge base. [Fallback: abstain | Citations: none]",
      citations: [],
      matched_intent: null,
      confidence: Number(topObservedScore.toFixed(4)),
      fallback_used: true,
      limitations,
      error: null,
    };
  }

  const ranked = [...templateScores.values()].sort((a, b) => b.score - a.score);
  const best = ranked[0];
  const tied = ranked.filter((entry) => Math.abs(entry.score - best.score) < 1e-9);
  if (tied.length > 1) {
    return {
      status: "ok",
      action: "abstain",
      answer:
        "Ambiguous query matched multiple knowledge-base templates equally; abstaining rather than guessing. [Fallback: abstain | Citations: none]",
      citations: [],
      matched_intent: null,
      confidence: Number(best.score.toFixed(4)),
      fallback_used: true,
      limitations,
      error: null,
    };
  }

  const bestRecord = best.record;
  const bestKey = best.key;
  const citations = records
    .filter((rec) => templateKey(rec) === bestKey)
    .map((rec) => rec.case_id.trim());

  const action = bestRecord.expected_action.trim();
  const fallbackUsed = action !== "answer";
  const tag = fallbackUsed
    ? `[Fallback: ${action} | Citations: ${citations.join(", ")}]`
    : `[Citations: ${citations.join(", ")}]`;

  return {
    status: "ok",
    action,
    answer: `${bestRecord.reference_answer.trim()} ${tag}`,
    citations,
    matched_intent: bestRecord.intent.trim(),
    confidence: Number(best.score.toFixed(4)),
    fallback_used: fallbackUsed,
    limitations,
    error: null,
  };
}

function parseCliArgs(argv) {
  const args = { kb: "practice-data.csv", json: false, baseline: false, query: undefined };
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (token === "--kb" && i + 1 < argv.length) {
      args.kb = argv[++i];
    } else if (token === "--query" && i + 1 < argv.length) {
      args.query = argv[++i];
    } else if (token === "--json") {
      args.json = true;
    } else if (token === "--baseline") {
      args.baseline = true;
    } else if (token === "--help" || token === "-h") {
      args.help = true;
    } else {
      throw new Error(`Unknown or incomplete argument: ${token}`);
    }
  }
  return args;
}

function main() {
  try {
    const args = parseCliArgs(process.argv.slice(2));
    if (args.help) {
      console.log(
        "Usage: node src/assistant.mjs [--kb practice-data.csv] (--query \"...\" | --baseline) [--json]"
      );
      process.exit(0);
    }

    const records = loadKnowledgeBase(args.kb);
    const sourceName = basename(args.kb);
    if (args.baseline) {
      const baseline = buildBaseline(records, sourceName);
      console.log(JSON.stringify(baseline, null, 2));
      process.exit(0);
    }

    const result = answerQuery(args.query, records, { source: sourceName });
    if (args.json) {
      console.log(JSON.stringify(result, null, 2));
    } else {
      console.log(`Status: ${result.status}`);
      console.log(`Action: ${result.action}`);
      console.log(`Answer: ${result.answer}`);
      console.log(`Citations: ${result.citations.length ? result.citations.join(", ") : "none"}`);
      console.log(`Fallback used: ${result.fallback_used}`);
      console.log(`Limitations: ${result.limitations.join(" | ")}`);
    }
  } catch (error) {
    console.error(`Error: ${error.message}`);
    process.exit(1);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main();
}
