// Evals never change in the same pull request as the code they judge
// (evals/README.md, evals/cases/README.md). The branch's diff against main,
// untracked files included, stands in for the pull request. CI enforces the
// rule on the real PR diff (scripts/pr_rules.py, the `pr rules` check); this
// hook stops an agent from building such a branch in the first place.
//
// PreToolUse, for Edit/Write/MultiEdit/NotebookEdit and Bash/PowerShell:
// blocks a write to evals/ when the branch already changes judged code, and
// a write to judged code when it already changes evals/. A shell command is
// read the way the shell will run it (lib.mjs shellCommands: quoting,
// variables, cd), and every program that is not a known reader counts as a
// writer, so sed -i, tee, cp, python -c and Set-Content are all caught.
// Redirect targets count for every program.
//
// PostToolUse, for Bash/PowerShell: judges the result, not the spelling.
// After the command ran, if the working tree now changes both sides, it
// reports that, so a write whose path was only known at run time (a script,
// a variable set by a command) is still caught. It cannot undo the write.
//
// Paths are compared in lower case: EVALS/ is evals/ on Windows and macOS.

import { execFileSync } from "node:child_process";
import path from "node:path";
import {
  baseVars,
  block,
  normalisePath,
  PROJECT_DIR,
  programName,
  readInput,
  relPath,
  shellCommands,
  targetPath,
} from "./lib.mjs";

const HOOK = "protect-evals-on-fix";
const JUDGED = /^(agent-api|tools|contracts|web)\//;
// Docs inside a package do not change behaviour, so they are not judged code.
const DOCS = /\.md(\.jinja)?$/;

const lower = (p) => p.replace(/\\/g, "/").toLowerCase();
const isEvals = (p) => /^evals(\/|$)/.test(lower(p));
const isJudged = (p) => JUDGED.test(lower(p)) && !DOCS.test(lower(p));
const sideOf = (p) => (isEvals(p) ? "evals" : isJudged(p) ? "judged" : null);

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

/** Files the branch changes against main, untracked included; null without main. */
function branchChanges() {
  const base =
    process.env.VERIFY_BASE ||
    git("merge-base", "HEAD", "origin/main") ||
    git("merge-base", "HEAD", "main");
  if (!base) return null; // No main to compare with: the pr rules check decides.
  return [
    ...git("diff", "--name-only", base).split("\n"),
    ...git("ls-files", "--others", "--exclude-standard").split("\n"),
  ].filter(Boolean);
}

const SPLIT =
  "keep this branch to one side. Put the eval change on its own branch off main and open a separate pull request; land it before or after the code change.";

function shown(list) {
  return list.slice(0, 3).join(", ") + (list.length > 3 ? ", ..." : "");
}

// --- reading a shell command --------------------------------------------------

// Programs that only read, or only move around. Anything else may write.
const READERS = new Set([
  "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ls",
  "dir", "tree", "wc", "file", "stat", "diff", "cmp", "echo", "printf", "true",
  "test", "[", "pwd", "realpath", "readlink", "basename", "dirname",
  "cd", "pushd", "popd", "chdir",
  "get-content", "gc", "type", "select-string", "sls", "get-childitem", "gci",
  "get-item", "gi", "test-path", "resolve-path", "get-location", "set-location",
  "sl", "push-location", "pop-location", "write-output", "write-host",
  "measure-object", "select-object", "where-object", "format-list", "out-host",
  // Talks to GitHub; a path it names is read (--body-file), never written.
  "gh",
]);
// Interpreters run code given as a word (python -c, node -e), so a path can
// sit inside a word rather than be one: their words are searched for paths.
const INTERPRETERS = new Set([
  "python", "python3", "py", "node", "deno", "bun", "ruby", "perl", "php",
  "sh", "bash", "zsh", "pwsh", "powershell", "uv", "uvx", "npx",
]);
const CD = new Set(["cd", "pushd", "chdir", "set-location", "sl", "push-location"]);
const GIT_READERS = new Set([
  "diff", "log", "show", "status", "grep", "blame", "ls-files", "rev-parse",
  "merge-base", "branch", "describe", "shortlog", "cat-file", "ls-tree",
  // Record or move what is already written; they write no file content.
  "add", "commit", "push", "fetch",
]);

function isReader(cmd) {
  const name = programName(cmd);
  if (name === "git") {
    const sub = cmd.words.slice(1).find((w) => !w.text.startsWith("-"));
    return Boolean(sub) && GIT_READERS.has(sub.text);
  }
  if (name === "sed") return !cmd.words.some((w) => /^(-i|--in-place)/.test(w.text));
  if (name === "find") {
    return !cmd.words.some((w) => /^-(delete|exec|execdir|ok|fprint)/.test(w.text));
  }
  return READERS.has(name);
}

const HEREDOC = /^<<(-?)\s*(?:'([^'\n]*)'|"([^"\n]*)"|\\?([^\s;&|<>()]+))/;

/** Index just past the heredoc body that starts at i (the line after <<DELIM). */
function pastHeredoc(s, i, delim, stripTabs) {
  while (i < s.length) {
    let nl = s.indexOf("\n", i);
    if (nl < 0) nl = s.length;
    let line = s.slice(i, nl).replace(/\r$/, "");
    if (stripTabs) line = line.replace(/^\t+/, "");
    i = nl + 1;
    if (line === delim) return i;
  }
  return s.length;
}

/**
 * The command line cut into segments at unquoted ; | & and newlines (outside
 * $( ) and ( )), each with the raw text after every unquoted > in it.
 * Heredoc bodies and PowerShell here-strings are text, not commands: they
 * are skipped (shellCommands skips them too).
 */
function segments(command, ps) {
  const s = String(command || "");
  const esc = ps ? "`" : "\\";
  const out = [];
  let start = 0;
  let depth = 0;
  let quote = null;
  let redirects = [];
  let heredocs = [];
  const cut = (end) => {
    out.push({ text: s.slice(start, end), redirects });
    redirects = [];
  };
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (quote) {
      if (c === esc && quote === '"') i++;
      else if (c === quote) quote = null;
      continue;
    }
    if (ps && c === "@" && (s[i + 1] === "'" || s[i + 1] === '"') && /^\r?\n/.test(s.slice(i + 2))) {
      const close = s.indexOf(`\n${s[i + 1]}@`, i + 2);
      i = close < 0 ? s.length : close + 2;
      continue;
    }
    if (!ps && c === "<" && s[i + 1] === "<" && s[i + 2] !== "<") {
      const m = HEREDOC.exec(s.slice(i));
      if (m) {
        heredocs.push({ delim: m[2] ?? m[3] ?? m[4], strip: m[1] === "-" });
        i += m[0].length - 1;
        continue;
      }
    }
    if (c === "\n" && heredocs.length) {
      if (depth === 0) cut(i);
      let at = i + 1;
      for (const h of heredocs) at = pastHeredoc(s, at, h.delim, h.strip);
      heredocs = [];
      if (depth === 0) start = at;
      i = at - 1;
      continue;
    }
    if (c === esc) {
      i++;
    } else if (c === "'" || c === '"') {
      quote = c;
    } else if (c === "(") {
      depth++;
    } else if (c === ")") {
      depth = Math.max(0, depth - 1);
    } else if (depth === 0 && (c === ";" || c === "\n" || c === "|" || (c === "&" && s[i + 1] !== ">"))) {
      cut(i);
      while (i + 1 < s.length && /[;|&\n]/.test(s[i + 1])) i++;
      start = i + 1;
    } else if (depth === 0 && c === ">") {
      let j = i + 1;
      while (s[j] === ">" || s[j] === "|") j++;
      if (s[j] === "&") {
        i = j;
        continue; // 2>&1: a descriptor, not a file
      }
      while (s[j] === " " || s[j] === "\t") j++;
      let k = j;
      let q = null;
      for (; k < s.length; k++) {
        const d = s[k];
        if (q) {
          if (d === esc && q === '"') k++;
          else if (d === q) q = null;
        } else if (d === esc) k++;
        else if (d === "'" || d === '"') q = d;
        else if (/[\s;|&<>()]/.test(d)) break;
      }
      if (k > j) redirects.push(s.slice(j, k));
      i = k - 1;
    }
  }
  cut(s.length);
  return out;
}

// A path-like piece inside any word, such as the string python -c is given.
const PATHLIKE = /(?:^|[\s'"(=,:;])(?:\.\/)?((?:evals|agent-api|tools|contracts|web)[\\/][^\s'"(),;]*)/gi;

function sidesInWord(text, cwd, searchInside) {
  const found = [];
  const rel = relPath(path.resolve(cwd, normalisePath(text)));
  if (rel) found.push(rel);
  if (searchInside) for (const m of text.matchAll(PATHLIKE)) found.push(m[1]);
  return found.filter((p) => sideOf(p));
}

/** Paths under evals/ or judged code that a shell command may write. */
function shellWrites(command, flavor) {
  const ps = flavor === "powershell";
  // One table for the whole line, so d=evals in one segment is seen by
  // echo x > $d/cases/x.yaml in the next.
  const vars = baseVars(ps);
  let cwd = PROJECT_DIR;
  const writes = [];
  for (const seg of segments(command, ps)) {
    for (const cmd of shellCommands(seg.text, flavor, vars)) {
      const name = programName(cmd);
      const dir = cmd.words[1];
      if (CD.has(name) && dir && !dir.dynamic) {
        cwd = path.resolve(cwd, normalisePath(dir.text));
        continue;
      }
      if (isReader(cmd)) continue;
      const inside = INTERPRETERS.has(name);
      for (const w of cmd.words.slice(1)) writes.push(...sidesInWord(w.text, cwd, inside));
    }
    for (const raw of seg.redirects) {
      const target = shellCommands(raw, flavor, vars)[0]?.words[0];
      if (target && !target.dynamic) writes.push(...sidesInWord(target.text, cwd, false));
    }
  }
  return writes;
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
