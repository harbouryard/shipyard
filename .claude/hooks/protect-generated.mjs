// Nothing under a generated/ folder is edited by hand (contracts/README.md,
// ADR 0004). The only writer is `make contracts`, which regenerates it from
// the models. Review 2026-12-10 A-8.
//
// PreToolUse, for Edit/Write/NotebookEdit: blocks a target under generated/,
// in any case (GENERATED/ is generated/ on Windows and macOS), with Windows
// stream suffixes and trailing dots removed and symlinks followed.
//
// PreToolUse, for Bash/PowerShell: blocks a command that may write under
// generated/, read the way the shell will run it (lib.mjs shellWriteTargets:
// quoting, variables, cd, braces, globs; every program not known to only
// read is a writer, so python -c, node -e, sc, ac and ni are too).
//
// PostToolUse, for Bash/PowerShell: judges the result, not the spelling. If
// the branch changes generated/ (against main: commits, staged, unstaged and
// untracked), it runs the contracts drift check, the same one as verify stage
// 5. A hand edit fails it however it was made (a script, a path built at run
// time, written and committed in one command); a real `make contracts`
// passes. A pass is remembered for the exact state of contracts/ and the
// lockfile, so the check runs once per change, not once per command. If the
// check cannot run, the hook reports that rather than passing.

import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import {
  block,
  branchChanges,
  gitOut,
  lowerPath,
  mainBase,
  PROJECT_DIR,
  readInput,
  realPath,
  relPath,
  shellWriteTargets,
  targetPath,
} from "./lib.mjs";

const HOOK = "protect-generated";
const WHY =
  "files under generated/ are written only by `make contracts` from the Pydantic models (contracts/README.md); a hand edit drifts and fails `make verify`.";
const INSTEAD =
  "edit the model under contracts/src/, run `make contracts`, and commit the model and generated/ together.";

const isGenerated = (p) => /(^|\/)generated(\/|$)/.test(lowerPath(p));
// A path-like piece inside any word or heredoc, such as the code python -c runs.
const PATHLIKE = /(?:^|[\s'"(=,:;`])(?:\.[\\/])?([^\s'"(),;`]*generated[\\/][^\s'"(),;`]*)/gi;

const input = readInput();
const tool = input.tool_name || "";
const event = input.hook_event_name || "PreToolUse";
const shell = tool === "Bash" || tool === "PowerShell";

// --- PostToolUse: the drift check ------------------------------------------------

/** Python that can import shipyard_contracts: the project's venv, else PATH. */
function python() {
  const venv = path.join(PROJECT_DIR, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  if (existsSync(venv)) return venv;
  return process.platform === "win32" ? "python" : "python3";
}

/** A digest of everything the drift check reads, or "" if git cannot say. */
function stateKey(base) {
  const head = gitOut("rev-parse", "HEAD");
  if (!head) return "";
  const hash = createHash("sha256");
  hash.update(`${base}\n${head}\n`);
  hash.update(gitOut("diff", "--binary", "HEAD", "--", "contracts", "pnpm-lock.yaml"));
  for (const rel of gitOut("ls-files", "--others", "--exclude-standard", "--", "contracts").split("\n").filter(Boolean)) {
    hash.update(`\n${rel}\n`);
    try {
      hash.update(readFileSync(path.join(PROJECT_DIR, rel)));
    } catch {
      hash.update("(unreadable)");
    }
  }
  return hash.digest("hex");
}

function cacheFile() {
  const p = gitOut("rev-parse", "--git-path", "shipyard/generated-ok");
  return p ? path.resolve(PROJECT_DIR, p) : null;
}

if (event === "PostToolUse") {
  if (!shell) process.exit(0);
  const changed = branchChanges();
  if (!changed) process.exit(0);
  const generated = changed.filter(isGenerated);
  if (generated.length === 0) process.exit(0);

  const outside = generated.filter((p) => !lowerPath(p).startsWith("contracts/generated/"));
  if (outside.length) {
    block(
      HOOK,
      `this branch changes ${outside.slice(0, 3).join(", ")}, under a generated/ folder that no checker in this repo regenerates; ${WHY}`,
      "undo the change (git restore, or git clean for new files) and change the source the folder is generated from.",
    );
  }

  const key = stateKey(mainBase());
  const cache = cacheFile();
  if (key && cache && existsSync(cache) && readFileSync(cache, "utf8").trim() === key) process.exit(0);

  const pythonPath = path.join(PROJECT_DIR, "contracts", "src");
  const r = spawnSync(python(), ["-m", "shipyard_contracts.export", "--check"], {
    cwd: PROJECT_DIR,
    env: {
      ...process.env,
      PYTHONPATH: [pythonPath, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
    },
    encoding: "utf8",
    timeout: 55_000,
  });
  const said = `${r.stdout || ""}${r.stderr || ""}`.trim().split("\n").slice(-5).join("\n");
  if (r.status === 0) {
    if (key && cache) {
      try {
        mkdirSync(path.dirname(cache), { recursive: true });
        writeFileSync(cache, `${key}\n`);
      } catch {
        // No cache: the check runs again next time, which is only slower.
      }
    }
    process.exit(0);
  }
  if (r.status === 1) {
    block(
      HOOK,
      `after this command generated/ no longer matches the models (${generated.slice(0, 3).join(", ")}): ${said}. ${WHY}`,
      `undo the hand edit with \`git restore contracts/generated\` (or revert the commit that made it), then ${INSTEAD}`,
    );
  }
  block(
    HOOK,
    `this branch changes generated/ and the contracts drift check could not run (${r.error?.message || `exit ${r.status}`}${said ? `: ${said}` : ""}), so a hand edit cannot be ruled out.`,
    "run `make setup`, then `make contracts`, so the check can run; if generated/ was edited by hand, restore it first.",
  );
}

// --- PreToolUse -------------------------------------------------------------------

if (shell) {
  const command = String(input.tool_input?.command || "");
  const flavor = tool === "PowerShell" ? "powershell" : "bash";
  const hits = shellWriteTargets(command, flavor, { pathlike: PATHLIKE }).filter(isGenerated);
  if (hits.length) {
    block(HOOK, `this command may write under generated/ (${hits.slice(0, 3).join(", ")}): ${command.trim().slice(0, 120)}`, INSTEAD);
  }
  process.exit(0);
}

const target = targetPath(input);
if (target) {
  const abs = path.resolve(PROJECT_DIR, target);
  const real = realPath(abs);
  for (const rel of [relPath(target), real && relPath(real)]) {
    if (rel && isGenerated(rel)) block(HOOK, `${rel} is a generated file; ${WHY}`, INSTEAD);
  }
}
process.exit(0);
