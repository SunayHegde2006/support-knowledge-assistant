import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, resolve } from "node:path";

const ORIGINALS = [
  "data-dictionary.csv",
  "learning-guide.pdf",
  "mock-input.json",
  "practice-data.csv",
  "submission-checklist.pdf",
  "task-brief.pdf",
  "validation-template.csv",
];

const TEXT_EXTENSIONS = new Set([".mjs", ".js", ".json", ".csv", ".md", ".txt", ".gitignore"]);
const SECRET_PATTERNS = [
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /\bsk-[A-Za-z0-9]{20,}\b/,
  /\bghp_[A-Za-z0-9]{20,}\b/,
  /\bAKIA[0-9A-Z]{16}\b/,
];

function walkFiles(dir, out = []) {
  for (const entry of readdirSync(dir)) {
    if (entry === ".git" || entry === ".unlazy" || entry === "node_modules") continue;
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      walkFiles(full, out);
    } else if (TEXT_EXTENSIONS.has(extname(entry)) || entry === ".gitignore") {
      out.push(full);
    }
  }
  return out;
}

function main() {
  const errors = [];

  for (const file of ORIGINALS) {
    if (!existsSync(resolve(file))) {
      errors.push(`Missing original supplied file: ${file}`);
    }
  }

  if (existsSync(resolve("validation-template.csv"))) {
    const tpl = readFileSync(resolve("validation-template.csv"), "utf8").trim().split(/\r?\n/);
    if (tpl.length !== 4 || tpl[1] !== "T01,Normal input,,,,") {
      errors.push("validation-template.csv appears modified from its original 3 template rows.");
    }
  }

  for (const file of walkFiles(resolve("."))) {
    const text = readFileSync(file, "utf8");
    for (const pat of SECRET_PATTERNS) {
      if (pat.test(text)) {
        errors.push(`Potential secret pattern ${pat} found in ${file}`);
      }
    }
  }

  if (!existsSync(resolve(".git"))) {
    errors.push("Git repository is not initialized (.git missing).");
  } else {
    try {
      const repoPath = resolve(".").replace(/\\/g, "/");
      const gitArgs = (args) => ["-c", `safe.directory=${repoPath}`, ...args];
      const branch = execFileSync("git", gitArgs(["branch", "--show-current"]), { encoding: "utf8" }).trim();
      if (!branch) {
        errors.push("Git repository has no active branch / initial commit.");
      }
      const head = execFileSync("git", gitArgs(["rev-parse", "--short", "HEAD"]), { encoding: "utf8" }).trim();
      if (!head) {
        errors.push("Git repository has no HEAD commit.");
      }
      const status = execFileSync("git", gitArgs(["status", "--porcelain"]), { encoding: "utf8" }).trim();
      if (status.length > 0) {
        errors.push(`Git working tree has uncommitted changes:\n${status}`);
      }
      execFileSync("git", gitArgs(["check-ignore", "-q", ".unlazy"]));
    } catch (err) {
      errors.push(`Git check failed: ${err.message}`);
    }
  }

  if (errors.length > 0) {
    console.error("REPO VERIFICATION FAILED:\n" + errors.map((e) => `  - ${e}`).join("\n"));
    process.exit(1);
  }

  console.log("REPO VERIFICATION PASSED");
}

main();
