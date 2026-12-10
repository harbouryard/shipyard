// Shared helpers for the project hooks. Node standard library only, so a hook
// starts in a fraction of a second and needs nothing installed.
//
// Contract: a hook reads the tool call as JSON on stdin. To block, it prints
// why and what to do instead on stderr and exits 2. Otherwise it exits 0.

import { readFileSync } from "node:fs";
import path from "node:path";

export const PROJECT_DIR = path.resolve(
  process.env.CLAUDE_PROJECT_DIR || process.cwd(),
);

export function readInput() {
  try {
    return JSON.parse(readFileSync(0, "utf8") || "{}");
  } catch {
    return {};
  }
}

/** Repo-relative path with forward slashes, or null when outside the repo. */
export function relPath(p) {
  if (!p) return null;
  const abs = path.resolve(PROJECT_DIR, p);
  let rel = path.relative(PROJECT_DIR, abs);
  if (process.platform === "win32") {
    // Drive letters and case can differ between the hook input and the env.
    const a = abs.toLowerCase();
    const root = PROJECT_DIR.toLowerCase();
    if (a === root || a.startsWith(root + path.sep)) {
      rel = abs.slice(PROJECT_DIR.length + 1);
    }
  }
  if (rel.startsWith("..") || path.isAbsolute(rel)) return null;
  return rel.split(path.sep).join("/");
}

/** The file path a file tool targets, or null. */
export function targetPath(input) {
  const t = input.tool_input || {};
  return t.file_path || t.notebook_path || null;
}

/** The text a file tool will write: whole new content for Write, the
 *  replacement strings for Edit/MultiEdit/NotebookEdit. */
export function newText(input) {
  const t = input.tool_input || {};
  if (typeof t.content === "string") return t.content;
  if (typeof t.new_string === "string") return t.new_string;
  if (Array.isArray(t.edits)) return t.edits.map((e) => e.new_string || "").join("\n");
  if (typeof t.new_source === "string") return t.new_source;
  return "";
}

/** The whole file as it will be after the edit (best effort). */
export function resultingContent(input) {
  const t = input.tool_input || {};
  if (typeof t.content === "string") return t.content;
  const file = targetPath(input);
  let text = "";
  try {
    text = readFileSync(path.resolve(PROJECT_DIR, file), "utf8");
  } catch {
    text = "";
  }
  const edits = Array.isArray(t.edits)
    ? t.edits
    : typeof t.new_string === "string"
      ? [t]
      : [];
  for (const e of edits) {
    if (!e.old_string) {
      text += e.new_string || "";
    } else if (e.replace_all) {
      text = text.split(e.old_string).join(e.new_string || "");
    } else {
      text = text.replace(e.old_string, () => e.new_string || "");
    }
  }
  return text;
}

export function block(hook, why, instead) {
  process.stderr.write(
    `BLOCKED by ${hook} hook.\nWhy: ${why}\nDo this instead: ${instead}\n`,
  );
  process.exit(2);
}
