// No tool is added without a declared risk tier (tools/README.md).
// A Python file under tools/src/ (fixtures aside) passes when:
//   - every ToolSpec(...) passes risk_tier="read" | "write" | "irreversible";
//   - a tool module (one that defines a *Input model) states its tier in the
//     module docstring: "risk tier `read`" and so on.
//
// Three ways a file can change, three checks:
//   PreToolUse  Edit/Write            checks the file as it will be after the edit.
//   PreToolUse  Bash/PowerShell       blocks a command that writes a .py file
//                                     under tools/src/, in any case (every
//                                     program not known to only read, globs
//                                     and braces too: lib.mjs
//                                     shellWriteTargets): its content
//                                     cannot be checked before it runs, so
//                                     tool files go through Edit or Write.
//   PostToolUse Bash/PowerShell       re-checks every changed or new .py file
//                                     under tools/src/, to catch a write the
//                                     pattern above missed (a script, a
//                                     generator), and reports it to fix now.

import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import {
  block,
  lowerPath,
  PROJECT_DIR,
  readInput,
  relPath,
  resultingContent,
  shellWriteTargets,
  targetPath,
} from "./lib.mjs";

const HOOK = "tool-risk-tier";
const TIERS = ["read", "write", "irreversible"];
const TIER_HELP =
  "use `read` for no side effects, `write` for changes we can undo, `irreversible` for anything that reaches people or systems outside ours and cannot be recalled; if unsure, pick the higher tier.";

// In any case: TOOLS/src/ is tools/src/ on Windows and macOS.
const isToolFile = (rel) => /^tools\/src\/.+\.py$/.test(lowerPath(rel)) && !/\/fixtures\//.test(lowerPath(rel));

/** The first risk-tier problem in a tool file, as [why, instead], or null. */
function problem(rel, text) {
  // Every ToolSpec( call, up to its matching close paren.
  let i = text.indexOf("ToolSpec(");
  while (i !== -1) {
    let depth = 0;
    let j = i + "ToolSpec".length;
    for (; j < text.length; j++) {
      if (text[j] === "(") depth++;
      else if (text[j] === ")" && --depth === 0) break;
    }
    const call = text.slice(i, j + 1);
    const name = (call.match(/name\s*=\s*["']([^"']+)["']/) || [])[1] || "a tool";
    const tier = (call.match(/risk_tier\s*=\s*["']([^"']*)["']/) || [])[1];
    if (tier === undefined) {
      return [
        `the ToolSpec for ${name} in ${rel} has no risk_tier. Every tool declares one, and before_tool_call gates on it.`,
        `add risk_tier="read" | "write" | "irreversible" to the ToolSpec, with a comment saying why: ${TIER_HELP}`,
      ];
    }
    if (!TIERS.includes(tier)) {
      return [`the ToolSpec for ${name} in ${rel} has risk_tier="${tier}", which is not a tier.`, TIER_HELP];
    }
    i = text.indexOf("ToolSpec(", j);
  }

  // A tool module declares its tier up front, like the reference tools do.
  if (/^class\s+\w+Input\s*\(\s*BaseModel\s*\)/m.test(text)) {
    const doc = (text.match(/^\s*(?:"""|''')([\s\S]*?)(?:"""|''')/) || [])[1] || "";
    const m = doc.match(/risk tier\s+`?(\w+)`?/i);
    if (!m || !TIERS.includes(m[1])) {
      return [
        `${rel} defines a tool input model but its module docstring declares no risk tier.`,
        `start the module with a docstring such as """Tool N, risk tier \`read\`: what it does.""", give its ToolSpec the same risk_tier in the registry, and ${TIER_HELP}`,
      ];
    }
  }
  return null;
}

// A path-like piece inside an interpreter word or heredoc (python -c '...').
const TOOL_PATHLIKE = /(?:^|[\s'"(=,:;`])(?:\.[\\/])?(tools[\\/]src[\\/][^\s'"(),;`]*\.py)\b/gi;
// Run code or check it, never write it; their PostToolUse re-check still applies.
const CHECKERS = ["ruff", "mypy", "pytest"];

/** The tool files a shell line may write, or null. */
function shellWrite(cmd, flavor) {
  const hits = shellWriteTargets(cmd, flavor, { pathlike: TOOL_PATHLIKE, extraReaders: CHECKERS }).filter(isToolFile);
  return hits.length ? hits.slice(0, 3).join(", ") : null;
}

/** Repo-relative .py files under tools/src/ that differ from HEAD or are new. */
function changedToolFiles() {
  let out = "";
  try {
    out = execFileSync("git", ["status", "--porcelain", "-uall", "--", "tools/src"], {
      cwd: PROJECT_DIR,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
      timeout: 3000,
    });
  } catch {
    return [];
  }
  return out
    .split("\n")
    .map((line) => line.slice(3).trim().replace(/^"|"$/g, ""))
    .map((p) => (p.includes(" -> ") ? p.split(" -> ")[1] : p))
    .filter((p) => p && isToolFile(p) && existsSync(path.join(PROJECT_DIR, p)));
}

const input = readInput();
const tool = input.tool_name || "";
const isShell = tool === "Bash" || tool === "PowerShell";

if (isShell && input.hook_event_name === "PostToolUse") {
  for (const rel of changedToolFiles()) {
    const found = problem(rel, readFileSync(path.join(PROJECT_DIR, rel), "utf8"));
    if (found) {
      // PostToolUse cannot undo the command; exit 2 puts this in front of the
      // agent so it fixes the file before doing anything else.
      process.stderr.write(
        `${HOOK} hook: the last command left a tool without a valid risk tier.\nWhy: ${found[0]}\nDo this now: ${found[1]}\n`,
      );
      process.exit(2);
    }
  }
  process.exit(0);
}

if (isShell) {
  const seg = shellWrite(String(input.tool_input?.command || ""), tool === "PowerShell" ? "powershell" : "bash");
  if (seg) {
    block(
      HOOK,
      `this command writes a Python file under tools/src/, and its risk tier cannot be checked before it runs: ${seg}`,
      "create or change tool modules and the registry with the Edit or Write tool, so this hook can check every ToolSpec's risk_tier first.",
    );
  }
  process.exit(0);
}

const rel = relPath(targetPath(input));
if (!rel || !isToolFile(rel)) process.exit(0);
const found = problem(rel, resultingContent(input));
if (found) block(HOOK, found[0], found[1]);
process.exit(0);
