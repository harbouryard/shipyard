// PreToolUse: evals never change in the same pull request as the code they
// judge (evals/README.md, evals/cases/README.md). The branch's diff against
// main stands in for the pull request, so this blocks:
//   - an edit under evals/ when the branch already changes judged code;
//   - an edit to judged code when the branch already changes evals/.

import { execFileSync } from "node:child_process";
import { block, PROJECT_DIR, readInput, relPath, targetPath } from "./lib.mjs";

const HOOK = "protect-evals-on-fix";
const JUDGED = /^(agent-api|tools|contracts|web)\//;

const isEvals = (p) => p.startsWith("evals/");
// Docs inside a package do not change behaviour, so they are not judged code.
const isJudged = (p) => JUDGED.test(p) && !p.endsWith(".md");

function git(...args) {
  try {
    return execFileSync("git", args, {
      cwd: PROJECT_DIR,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      timeout: 3000,
    }).trim();
  } catch {
    return "";
  }
}

const rel = relPath(targetPath(readInput()));
if (!rel || !(isEvals(rel) || isJudged(rel))) process.exit(0);

const base =
  process.env.VERIFY_BASE ||
  git("merge-base", "HEAD", "main") ||
  git("merge-base", "HEAD", "origin/main");
if (!base) process.exit(0); // No main to compare with: CI still checks.

const changed = new Set(
  [
    ...git("diff", "--name-only", base).split("\n"),
    ...git("ls-files", "--others", "--exclude-standard").split("\n"),
  ].filter(Boolean),
);
changed.delete(rel);

const clash = [...changed].filter(isEvals(rel) ? isJudged : isEvals);
if (clash.length > 0) {
  const shown = clash.slice(0, 3).join(", ") + (clash.length > 3 ? ", ..." : "");
  const why = isEvals(rel)
    ? `${rel} is under evals/, and this branch already changes code the evals judge (${shown}). An eval that moves with the code it scores can be bent to pass it.`
    : `${rel} is code the evals judge, and this branch already changes evals/ (${shown}). An eval that moves with the code it scores can be bent to pass it.`;
  block(
    HOOK,
    why,
    "keep this branch to one side. Put the eval change on its own branch off main and open a separate pull request; land it before or after the code change.",
  );
}
process.exit(0);
