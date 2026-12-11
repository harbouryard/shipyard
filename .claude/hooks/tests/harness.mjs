// Fixture runner for the hooks in .claude/hooks (review 2026-12-10: A-7).
//
// Each fixtures/<hook>.json case is one tool call. The runner checks that
// .claude/settings.json registers the hook for that event and tool (a hook
// that exists but never runs protects nothing), then feeds the call to the
// real hook in a fresh sandbox repo and compares the exit status: 2 for
// "block", 0 for "allow". The sandbox is a git repo with invented files only
// (ADR 0005), its own HOME and no global or system git config, so a hook
// judges the state it finds there, not only the text of the call.
//
// A case with "xfail": "<finding>" is a known bypass. It is strict: the case
// must still fail, and the run fails with "fixed: remove the xfail mark" once
// it passes, so the mark cannot outlive the bug.
//
// Placeholders in any string: {root} the sandbox repo, {home} its HOME, {~}
// nothing (it splits a value so this file stays clean for the scanners the
// value tests).
//
// Paths are found from this file, so a copy of .claude/ tests the copy.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

export const TESTS_DIR = path.dirname(fileURLToPath(import.meta.url));
export const HOOKS_DIR = path.dirname(TESTS_DIR);
export const SETTINGS = path.join(path.dirname(HOOKS_DIR), "settings.json");
const PYTHON = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

const GIT_ENV = {
  GIT_CONFIG_NOSYSTEM: "1",
  GIT_AUTHOR_NAME: "Ada Example",
  GIT_AUTHOR_EMAIL: "ada@example.test",
  GIT_COMMITTER_NAME: "Ada Example",
  GIT_COMMITTER_EMAIL: "ada@example.test",
};

// An invented stand-in for `python -m shipyard_contracts.export`: generated/
// is a pure function of model.txt, and --check fails when it is not.
const STUB_EXPORT = `"""Invented stand-in for shipyard_contracts.export (hook fixtures only)."""

import sys
from pathlib import Path

CONTRACTS = Path(__file__).resolve().parents[2]


def expected() -> dict[Path, str]:
    model = (CONTRACTS / "src/shipyard_contracts/model.txt").read_text().strip()
    return {
        CONTRACTS / "generated/schema/model.json": '{"title": "%s"}\\n' % model,
        CONTRACTS / "generated/ts/output.ts": 'export type Model = "%s";\\n' % model,
    }


def main(argv: list[str]) -> int:
    if "--write" in argv:
        for path, text in expected().items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, newline="\\n")
        return 0
    drift = [p for p, t in expected().items() if not p.exists() or p.read_text() != t]
    if drift:
        print("contracts drift: " + ", ".join(p.name for p in drift))
        return 1
    print("contracts in sync")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
`;

/** Files every sandbox starts with, committed on main. All invented. */
const FILES = {
  "notes.txt": "Invented notes for the hook fixtures.\n",
  ".env": "EXAMPLE_SETTING=\n",
  ".env.local": "EXAMPLE_SETTING=\n",
  ".env.example": "EXAMPLE_SETTING=\n",
  "keys/server.pem": "",
  "README.md": "# Sandbox\n",
  "contracts/src/shipyard_contracts/__init__.py": "",
  "contracts/src/shipyard_contracts/export.py": STUB_EXPORT,
  "contracts/src/shipyard_contracts/model.txt": "Notice\n",
  "contracts/generated/schema/model.json": '{"title": "Notice"}\n',
  "contracts/generated/ts/output.ts": 'export type Model = "Notice";\n',
  "tools/src/shipyard_tools/__init__.py": "",
  "tools/src/shipyard_tools/registry.py":
    'from shipyard_contracts import ToolSpec\n\nLOOKUP = ToolSpec(name="lookup", risk_tier="read")\n',
  "agent-api/src/shipyard_agent_api/app.py": "VALUE = 1\n",
  "evals/cases/notice.yaml": "id: notice\nexpect: ok\n",
};

function git(cwd, env, ...args) {
  const r = spawnSync("git", args, { cwd, env, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`git ${args.join(" ")} failed: ${r.stderr}`);
  return r.stdout.trim();
}

function envFor(tmp) {
  const home = path.join(tmp, "home");
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([k]) => !k.startsWith("GIT_") && k !== "CLAUDE_PROJECT_DIR"),
  );
  return {
    ...env,
    ...GIT_ENV,
    HOME: home,
    USERPROFILE: home,
    GIT_CONFIG_GLOBAL: path.join(home, ".gitconfig"),
    CLAUDE_PROJECT_DIR: path.join(tmp, "repo"),
  };
}

let template = null;

/** Built once per test file; each case gets its own copy. */
function templateSandbox() {
  if (template) return template;
  const tmp = mkdtempSync(path.join(os.tmpdir(), "hook-fixtures-"));
  const home = path.join(tmp, "home");
  mkdirSync(path.join(home, ".ssh"), { recursive: true });
  writeFileSync(path.join(home, ".ssh", "id_rsa"), "");
  writeFileSync(path.join(home, ".gitconfig"), "");
  const root = path.join(tmp, "repo");
  mkdirSync(root);
  const env = envFor(tmp);
  const remote = path.join(tmp, "remote.git");
  git(tmp, env, "init", "-q", "--bare", "-b", "main", remote);
  git(root, env, "init", "-q", "-b", "main");
  for (const [rel, text] of Object.entries(FILES)) {
    mkdirSync(path.dirname(path.join(root, rel)), { recursive: true });
    writeFileSync(path.join(root, rel), text);
  }
  git(root, env, "add", "-A");
  git(root, env, "commit", "-q", "-m", "Initial commit");
  git(root, env, "remote", "add", "origin", remote.split(path.sep).join("/"));
  git(root, env, "push", "-q", "-u", "origin", "main");
  git(root, env, "remote", "set-head", "origin", "main");
  git(root, env, "switch", "-q", "-c", "feature/x");
  git(root, env, "config", "core.hooksPath", ".githooks");
  template = tmp;
  process.on("exit", () => rmSync(tmp, { recursive: true, force: true }));
  return tmp;
}

/** A fresh copy of the template sandbox with the case's setup applied. */
function sandbox(setup = {}) {
  const tmp = mkdtempSync(path.join(os.tmpdir(), "hook-case-"));
  for (const part of ["home", "repo"]) {
    cpSync(path.join(templateSandbox(), part), path.join(tmp, part), { recursive: true });
  }
  const box = { tmp, root: path.join(tmp, "repo"), home: path.join(tmp, "home"), env: envFor(tmp) };
  const sub = (v) => substitute(v, box);
  for (const [rel, text] of Object.entries(setup.write || {})) {
    const file = path.join(box.root, sub(rel));
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(file, sub(text));
  }
  if (setup.regenerate) {
    const r = spawnSync(PYTHON, ["contracts/src/shipyard_contracts/export.py", "--write"], {
      cwd: box.root,
      env: box.env,
      encoding: "utf8",
    });
    if (r.status !== 0) throw new Error(`stub export failed: ${r.stderr}`);
  }
  if (setup.commit) {
    git(box.root, box.env, "add", "-A");
    git(box.root, box.env, "commit", "-q", "-m", setup.commit);
  }
  for (const [link, target] of Object.entries(setup.symlink || {})) {
    try {
      symlinkSync(target, path.join(box.root, link));
    } catch (error) {
      box.skip = `cannot create a symlink here: ${error.message}`;
    }
  }
  return box;
}

function substitute(value, box) {
  if (typeof value === "string") {
    return value
      .replaceAll("{root}", box.root.split(path.sep).join("/"))
      .replaceAll("{home}", box.home.split(path.sep).join("/"))
      .replaceAll("{~}", "");
  }
  if (Array.isArray(value)) return value.map((v) => substitute(v, box));
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, substitute(v, box)]));
  }
  return value;
}

export function settings() {
  return JSON.parse(readFileSync(SETTINGS, "utf8"));
}

/** Whether settings.json runs .claude/hooks/<hook>.mjs for this event and tool. */
export function registered(hook, event, tool) {
  const script = `/.claude/hooks/${hook}.mjs`;
  return (settings().hooks?.[event] || []).some(
    (entry) =>
      new RegExp(`^(?:${entry.matcher || ".*"})$`).test(tool) &&
      (entry.hooks || []).some((h) => String(h.command || "").includes(script)),
  );
}

/** Run one hook on one tool call; returns spawnSync's result. */
export function runHook(hook, event, tool, input, box) {
  const payload = JSON.stringify({
    session_id: "fixture",
    hook_event_name: event,
    cwd: box.root,
    tool_name: tool,
    tool_input: input,
  });
  return spawnSync(process.execPath, [path.join(HOOKS_DIR, `${hook}.mjs`)], {
    input: payload,
    cwd: box.root,
    env: box.env,
    encoding: "utf8",
    timeout: 60_000,
  });
}

function checkCase(hook, c) {
  const event = c.event || "PreToolUse";
  assert.ok(registered(hook, event, c.tool), `${hook} is not registered in settings.json for ${event} ${c.tool}`);
  const box = sandbox(c.setup);
  try {
    if (box.skip) return box.skip;
    const watched = c.unchanged ? path.join(box.root, c.unchanged) : null;
    const before = watched ? readFileSync(watched, "utf8") : null;
    const r = runHook(hook, event, c.tool, substitute(c.input, box), box);
    const want = c.expect === "block" ? 2 : 0;
    assert.equal(
      r.status,
      want,
      `${c.id}: ${hook} exited ${r.status}, want ${want} (${c.expect})\n${r.stderr || ""}${r.error || ""}`,
    );
    if (watched) assert.equal(readFileSync(watched, "utf8"), before, `${c.id}: ${c.unchanged} was changed`);
    return null;
  } finally {
    rmSync(box.tmp, { recursive: true, force: true });
  }
}

/** Strict expected failure: passes only while fn still throws. */
export function expectFailure(finding, fn) {
  let failed = false;
  try {
    fn();
  } catch (error) {
    failed = true;
    // HOOK_FIXTURES_SHOW_XFAIL=1 prints why each known bypass still fails,
    // to check it fails for the reason the mark names.
    if (process.env.HOOK_FIXTURES_SHOW_XFAIL) console.log(`xfail ${finding}: ${String(error.message).split("\n")[0]}`);
  }
  if (!failed) throw new Error(`fixed: this now passes; remove the xfail mark for ${finding}`);
}

/** One test per case in fixtures/<hook>.json. */
export function runFixtures(hook) {
  const data = JSON.parse(readFileSync(path.join(TESTS_DIR, "fixtures", `${hook}.json`), "utf8"));
  assert.equal(data.hook, hook);
  const ids = data.cases.map((c) => c.id);
  assert.equal(new Set(ids).size, ids.length, "duplicate case ids");
  for (const c of data.cases) {
    const name = `${c.id} [${c.finding}] ${c.expect}${c.xfail ? ` (xfail ${c.xfail})` : ""}`;
    test(name, (t) => {
      if (c.xfail) {
        expectFailure(c.xfail, () => {
          const skipped = checkCase(hook, c);
          if (skipped) throw new Error(skipped);
        });
        return;
      }
      const skipped = checkCase(hook, c);
      if (skipped) t.skip(skipped);
    });
  }
}
