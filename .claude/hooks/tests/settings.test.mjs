// The hooks as a set (review 2026-12-10: A-7, N-5): every hook file parses,
// every hook is registered, every registered command names a hook that
// exists, and every matcher names a tool Claude Code has.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { expectFailure, HOOKS_DIR, settings } from "./harness.mjs";

// Tool names a hook matcher may use. MultiEdit is not one: Claude Code
// reports "MultiEdit matches no known tool" (N-5).
const KNOWN_TOOLS = new Set([
  "Agent", "Bash", "Edit", "ExitPlanMode", "Glob", "Grep", "NotebookEdit", "PowerShell",
  "Read", "Skill", "Task", "TodoWrite", "WebFetch", "WebSearch", "Write",
]);

const HOOK_COMMAND = /^node "\$CLAUDE_PROJECT_DIR\/\.claude\/hooks\/([\w-]+\.mjs)"$/;

function entries() {
  return Object.entries(settings().hooks || {}).flatMap(([event, list]) =>
    (list || []).map((entry) => ({ event, ...entry })),
  );
}

function mjsFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
    d.isDirectory() ? mjsFiles(path.join(dir, d.name)) : d.name.endsWith(".mjs") ? [path.join(dir, d.name)] : [],
  );
}

test("every .mjs under .claude/hooks parses (node --check) [A-7]", () => {
  const files = mjsFiles(HOOKS_DIR);
  assert.ok(files.length > 0);
  for (const file of files) {
    const r = spawnSync(process.execPath, ["--check", file], { encoding: "utf8" });
    assert.equal(r.status, 0, `${path.relative(HOOKS_DIR, file)} does not parse:\n${r.stderr}`);
  }
});

test("every registered command runs a hook that exists [A-7]", () => {
  for (const entry of entries()) {
    for (const hook of entry.hooks || []) {
      const m = HOOK_COMMAND.exec(String(hook.command || ""));
      assert.ok(m, `unexpected hook command shape: ${hook.command}`);
      assert.ok(existsSync(path.join(HOOKS_DIR, m[1])), `${m[1]} is registered but missing`);
    }
  }
});

test("every hook file is registered [A-7]", () => {
  const registered = new Set(
    entries().flatMap((e) => (e.hooks || []).map((h) => HOOK_COMMAND.exec(String(h.command || ""))?.[1])),
  );
  const hooks = readdirSync(HOOKS_DIR).filter((f) => f.endsWith(".mjs") && f !== "lib.mjs");
  for (const hook of hooks) assert.ok(registered.has(hook), `${hook} is in .claude/hooks but never runs`);
});

test("every matcher names a known tool [N-5] (xfail N-5)", () => {
  expectFailure("N-5", () => {
    for (const entry of entries()) {
      for (const tool of String(entry.matcher || "").split("|")) {
        assert.ok(KNOWN_TOOLS.has(tool) || tool.startsWith("mcp__"), `${entry.event} matcher names ${tool}, which is no tool`);
      }
    }
  });
});
