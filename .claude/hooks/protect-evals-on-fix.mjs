// Evals never change in the same pull request as the code they judge
// (evals/README.md, evals/cases/README.md). The branch's diff against main,
// untracked files included, stands in for the pull request. CI enforces the
// rule on the real PR diff (scripts/pr_rules.py, the `pr rules` check); this
// hook stops an agent from building such a branch in the first place.
//
// PreToolUse, for Edit/Write/NotebookEdit and Bash/PowerShell:
// blocks a write to evals/ when the branch already changes judged code, and
// a write to judged code when it already changes evals/. A shell command is
// read the way the shell will run it (lib.mjs shellWriteTargets: quoting,
// variables, cd, braces, globs), and every program that is not a known
// reader counts as a writer, so sed -i, tee, cp, python -c and Set-Content
// are all caught. Redirect targets count for every program.
//
// PostToolUse, for Bash/PowerShell: judges the result, not the spelling.
// After the command ran, if the working tree now changes both sides, it
// reports that, so a write whose path was only known at run time (a script,
// a variable set by a command) is still caught. It cannot undo the write.
//
// Paths are compared in lower case: EVALS/ is evals/ on Windows and macOS.

import {
  block,
  branchChanges,
  lowerPath as lower,
  readInput,
  relPath,
  shellWriteTargets,
  targetPath,
} from "./lib.mjs";

const HOOK = "protect-evals-on-fix";
const JUDGED = /^(agent-api|tools|contracts|web)\//;
// Docs inside a package do not change behaviour, so they are not judged code.
// Markdown under a fixtures/ folder is data the code loads (memo-007 feeds the
// injection eval), so it is judged code. Same rule as scripts/pr_rules.py.
const DOCS = /\.md(\.jinja)?$/;
const isDoc = (l) => DOCS.test(l) && !l.includes("/fixtures/");

const isEvals = (p) => /^evals(\/|$)/.test(lower(p));
const isJudged = (p) => JUDGED.test(lower(p)) && !isDoc(lower(p));
const sideOf = (p) => (isEvals(p) ? "evals" : isJudged(p) ? "judged" : null);

const SPLIT =
  "keep this branch to one side. Put the eval change on its own branch off main and open a separate pull request; land it before or after the code change.";

function shown(list) {
  return list.slice(0, 3).join(", ") + (list.length > 3 ? ", ..." : "");
}

// A path-like piece inside any word, such as the string python -c is given.
const PATHLIKE = /(?:^|[\s'"(=,:;])(?:\.\/)?((?:evals|agent-api|tools|contracts|web)[\\/][^\s'"(),;]*)/gi;

/** Paths under evals/ or judged code that a shell command may write. */
function shellWrites(command, flavor) {
  return shellWriteTargets(command, flavor, { pathlike: PATHLIKE }).filter((p) => sideOf(p));
}

// --- deciding ---------------------------------------------------------------------

const input = readInput();
const tool = input.tool_name || "";
const event = input.hook_event_name || "PreToolUse";
const shell = tool === "Bash" || tool === "PowerShell";

if (event === "PostToolUse") {
  if (!shell) process.exit(0);
  const changed = branchChanges();
  if (!changed) process.exit(0);
  const evals = changed.filter(isEvals);
  const judged = changed.filter(isJudged);
  if (evals.length && judged.length) {
    block(
      HOOK,
      `after this command the branch changes both evals/ (${shown(evals)}) and code the evals judge (${shown(judged)}). An eval that moves with the code it scores can be bent to pass it, and the pr rules check will fail this pull request.`,
      `undo the side this command just changed (git restore or git clean on those paths), then ${SPLIT}`,
    );
  }
  process.exit(0);
}

let targets;
if (shell) {
  const command = String(input.tool_input?.command || "");
  targets = shellWrites(command, tool === "PowerShell" ? "powershell" : "bash");
} else {
  const rel = relPath(targetPath(input));
  targets = rel ? [rel] : [];
}
const sides = new Set(targets.map(sideOf).filter(Boolean));
if (sides.size === 0) process.exit(0);

const changed = branchChanges();
if (!changed) process.exit(0);
const touched = new Set(targets.map(lower));
const others = changed.filter((p) => !touched.has(lower(p)));

for (const side of sides) {
  const clash = others.filter(side === "evals" ? isJudged : isEvals);
  if (clash.length === 0) continue;
  const target = targets.find((p) => sideOf(p) === side);
  const why =
    side === "evals"
      ? `${target} is under evals/, and this branch already changes code the evals judge (${shown(clash)}). An eval that moves with the code it scores can be bent to pass it.`
      : `${target} is code the evals judge, and this branch already changes evals/ (${shown(clash)}). An eval that moves with the code it scores can be bent to pass it.`;
  block(HOOK, why, SPLIT);
}
process.exit(0);
