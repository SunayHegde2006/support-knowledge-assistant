import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

const REQUIRED_ORIGINALS = [
  "data-dictionary.csv",
  "learning-guide.pdf",
  "mock-input.json",
  "practice-data.csv",
  "submission-checklist.pdf",
  "task-brief.pdf",
  "validation-template.csv",
];

const DOCS = ["README.md", "REPORT.md", "USER_MANUAL.md"];

function checkMarkdownLinks(docPath, errors) {
  const content = readFileSync(resolve(docPath), "utf8");
  const baseDir = dirname(resolve(docPath));
  const linkRe = /\[[^\]]+\]\(([^)]+)\)/g;
  let match;
  while ((match = linkRe.exec(content)) !== null) {
    const rawTarget = match[1].trim();
    if (/^(https?:|mailto:|#)/i.test(rawTarget)) continue;
    const cleanPath = rawTarget.split("#")[0];
    if (!cleanPath) continue;
    const resolvedTarget = resolve(baseDir, cleanPath);
    if (!existsSync(resolvedTarget)) {
      errors.push(`${docPath}: broken relative link target '${rawTarget}'`);
    }
  }
  return content;
}

function main() {
  const errors = [];
  const contents = {};

  for (const doc of DOCS) {
    if (!existsSync(resolve(doc))) {
      errors.push(`Missing required documentation file: ${doc}`);
      continue;
    }
    const text = checkMarkdownLinks(doc, errors);
    if (text.trim().length < 200) {
      errors.push(`${doc}: unexpectedly short (< 200 chars)`);
    }
    contents[doc] = text;
  }

  if (contents["USER_MANUAL.md"]) {
    for (const orig of REQUIRED_ORIGINALS) {
      if (!contents["USER_MANUAL.md"].includes(orig)) {
        errors.push(`USER_MANUAL.md does not reference supplied file '${orig}'`);
      }
    }
  }

  if (contents["REPORT.md"]) {
    const baseline = JSON.parse(readFileSync(resolve("outputs/baseline.json"), "utf8"));
    const validationCsv = readFileSync(resolve("outputs/validation-results.csv"), "utf8").trim().split(/\r?\n/);
    const passCount = validationCsv.slice(1).filter((line) => line.includes(",PASS,")).length;

    if (!contents["REPORT.md"].includes(String(baseline.total_records))) {
      errors.push(`REPORT.md does not state baseline total_records (${baseline.total_records})`);
    }
    if (!contents["REPORT.md"].includes(`${passCount}/${passCount}`)) {
      // Check individual T01..T06 presence
      for (let i = 1; i <= passCount; i++) {
        const id = `T0${i}`;
        if (!contents["REPORT.md"].includes(id)) {
          errors.push(`REPORT.md missing validation case '${id}'`);
        }
      }
    }
  }

  if (errors.length > 0) {
    console.error("DOCS VERIFICATION FAILED:\n" + errors.map((e) => `  - ${e}`).join("\n"));
    process.exit(1);
  }

  console.log(`DOCS VERIFICATION PASSED (${DOCS.length} docs checked, all links and references valid)`);
}

main();

