// Shared helpers for the project hooks. Node standard library only, so a hook
// starts in a fraction of a second and needs nothing installed.
//
// Contract: a hook reads the tool call as JSON on stdin. To block, it prints
// why and what to do instead on stderr and exits 2. Otherwise it exits 0.

import { existsSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import os from "node:os";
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

// --- Shell commands -----------------------------------------------------------
//
// Hooks judge what a command does, not how it is spelled, so they read it the
// way the shell will: quotes and escapes resolved ('.e''nv', ".e"nv, .e\nv,
// $'\x2eenv', PowerShell `.env and ('.e'+'nv') all become .env), variables
// set earlier in the same command substituted, and commands nested in $( ),
// backticks and pipelines checked too. Best effort: a value only known at run
// time (an unknown variable, a command substitution) leaves its word marked
// `dynamic`, and each hook decides what that means for it.

const PS_ESCAPES = { 0: "\0", a: "\x07", b: "\b", e: "\x1b", f: "\f", n: "\n", r: "\r", t: "\t", v: "\v" };
const ANSI_C = { a: "\x07", b: "\b", e: "\x1b", E: "\x1b", f: "\f", n: "\n", r: "\r", t: "\t", v: "\v" };

function decodeAnsiC(body) {
  return body.replace(/\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|[0-7]{1,3}|.)/gs, (_, e) => {
    if (e[0] === "x" || e[0] === "u") return String.fromCharCode(parseInt(e.slice(1), 16));
    if (/^[0-7]+$/.test(e)) return String.fromCharCode(parseInt(e, 8));
    return ANSI_C[e] ?? e;
  });
}

/** PowerShell ('.e'+'nv') -> '.env', for literals joined with + in parentheses. */
function joinPsConcat(s) {
  const lit = String.raw`(?:'(?:[^']|'')*'|"[^"\`$]*")`;
  const re = new RegExp(String.raw`\(\s*(${lit}(?:\s*\+\s*${lit})+)\s*\)`, "g");
  return s.replace(re, (_, inner) => {
    const parts = inner.match(new RegExp(lit, "g")) || [];
    const value = parts
      .map((p) => (p[0] === "'" ? p.slice(1, -1).replace(/''/g, "'") : p.slice(1, -1)))
      .join("");
    return ` '${value.replace(/'/g, "''")}' `;
  });
}

/** Index just past a heredoc body that starts at i (the line after <<DELIM). */
function skipHeredoc(s, i, delim, stripTabs) {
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

const HEREDOC = /^<<(-?)\s*(?:'([^'\n]*)'|"([^"\n]*)"|\\?([^\s;&|<>()]+))/;

/** Index of the ) closing the ( at s[open], skipping quotes and heredocs. */
function matchParen(s, open, ps) {
  let depth = 0;
  const heredocs = [];
  for (let i = open; i < s.length; i++) {
    const c = s[i];
    if (c === "\n" && heredocs.length) {
      let at = i + 1;
      for (const h of heredocs.splice(0)) at = skipHeredoc(s, at, h.delim, h.strip);
      i = at - 1;
      continue;
    }
    if (c === "'") {
      const end = s.indexOf("'", i + 1);
      i = end < 0 ? s.length : end;
    } else if (c === '"') {
      let j = i + 1;
      while (j < s.length && s[j] !== '"') j += s[j] === (ps ? "`" : "\\") ? 2 : 1;
      i = j;
    } else if (!ps && c === "\\") {
      i++;
    } else if (!ps && c === "<" && s[i + 1] === "<" && s[i + 2] !== "<") {
      const m = HEREDOC.exec(s.slice(i));
      if (m) {
        heredocs.push({ delim: m[2] ?? m[3] ?? m[4], strip: m[1] === "-" });
        i += m[0].length - 1;
      }
    } else if (c === "(") {
      depth++;
    } else if (c === ")" && --depth === 0) {
      return i;
    }
  }
  return s.length;
}

/** The variables a fresh shell starts with (HOME and friends). */
export function baseVars(ps) {
  const home = os.homedir();
  if (ps) {
    const vars = { home, pwd: process.cwd() };
    for (const [k, v] of Object.entries(process.env)) vars[`env:${k.toLowerCase()}`] = v;
    return vars;
  }
  return { HOME: process.env.HOME || home, USERPROFILE: process.env.USERPROFILE || home };
}

/**
 * The simple commands in a Bash or PowerShell command line, in order.
 * Each is { words: [{ text, dynamic }], assigns: { NAME: value } }, where
 * assigns are the variables it sets (NAME=v cmd, export, env NAME=v cmd,
 * PowerShell $NAME = v and $env:NAME = v).
 */
export function shellCommands(command, flavor = "bash", vars = null) {
  const ps = flavor === "powershell";
  const esc = ps ? "`" : "\\";
  const s = ps ? joinPsConcat(String(command || "")) : String(command || "");
  vars = vars || baseVars(ps);
  const out = [];
  const nested = [];
  let words = [];
  let word = null;
  let psAssign = null;
  let heredocs = [];

  const key = (name) => (ps ? name.toLowerCase() : name);
  const lookup = (name) => vars[key(name)];
  const startWord = () => {
    if (!word) word = { text: "", dynamic: false };
  };
  const endWord = () => {
    if (word) words.push(word);
    word = null;
  };
  const endCommand = () => {
    endWord();
    const assigns = {};
    if (psAssign) {
      const value = words.map((w) => w.text).join(" ");
      vars[key(psAssign)] = value;
      assigns[psAssign.replace(/^env:/i, "")] = value;
      words = [];
      psAssign = null;
    }
    // Leading NAME=value words, and `env`/`export` forms.
    let k = 0;
    for (;;) {
      const w = words[k];
      if (!w) break;
      if (!ps && /^(export|declare|local|readonly|typeset)$/.test(w.text) && k === 0) {
        for (const a of words.slice(1)) {
          const m = /^([A-Za-z_]\w*)=(.*)$/s.exec(a.text);
          if (m) assigns[m[1]] = vars[m[1]] = m[2];
        }
        k = words.length;
        break;
      }
      if (!ps && w.text === "env") {
        k++;
        while (words[k] && /^-/.test(words[k].text)) k += words[k].text === "-u" ? 2 : 1;
        continue;
      }
      const m = ps ? null : /^([A-Za-z_]\w*)=(.*)$/s.exec(w.text);
      if (!m) break;
      assigns[m[1]] = vars[m[1]] = m[2];
      k++;
    }
    const rest = words.slice(k);
    if (rest.length || Object.keys(assigns).length) out.push({ words: rest, assigns });
    out.push(...nested.splice(0));
    words = [];
  };

  /** $... at s[j]; appends to `word`, returns the index after it. */
  const expand = (j) => {
    const n = s[j + 1];
    if (!ps && n === "'") {
      let k = j + 2;
      while (k < s.length && s[k] !== "'") k += s[k] === "\\" ? 2 : 1;
      word.text += decodeAnsiC(s.slice(j + 2, k));
      return k + 1;
    }
    if (n === "(") {
      const end = matchParen(s, j + 1, ps);
      nested.push(...shellCommands(s.slice(j + 2, end), flavor, vars));
      word.dynamic = true;
      return end + 1;
    }
    if (n === "{") {
      const end = s.indexOf("}", j + 2);
      if (end < 0) {
        word.text += "$";
        return j + 1;
      }
      const name = s.slice(j + 2, end);
      const value = /^[A-Za-z_][\w:]*$/.test(name) ? lookup(name) : undefined;
      if (value === undefined) word.dynamic = true;
      else word.text += value;
      return end + 1;
    }
    const m = (ps ? /^(?:env:)?[A-Za-z_]\w*/i : /^[A-Za-z_]\w*/).exec(s.slice(j + 1));
    if (!m) {
      if (n && /[0-9@*#?$!-]/.test(n) && !ps) {
        word.dynamic = true;
        return j + 2;
      }
      word.text += "$";
      return j + 1;
    }
    const value = lookup(m[0]);
    if (value === undefined) word.dynamic = true;
    else word.text += value;
    return j + 1 + m[0].length;
  };

  let i = 0;
  while (i < s.length) {
    const c = s[i];
    if (c === "\n") {
      endCommand();
      i++;
      for (const h of heredocs.splice(0)) i = skipHeredoc(s, i, h.delim, h.strip);
      continue;
    }
    if (c === " " || c === "\t" || c === "\r") {
      endWord();
      i++;
      continue;
    }
    if (!word && c === "#") {
      while (i < s.length && s[i] !== "\n") i++;
      continue;
    }
    if (ps && !word && !words.length && !psAssign) {
      const m = /^\$((?:env:)?[A-Za-z_]\w*)\s*=(?!=)\s*/i.exec(s.slice(i));
      if (m) {
        psAssign = m[1];
        i += m[0].length;
        continue;
      }
    }
    if (c === ";" || c === "|" || c === "&") {
      endCommand();
      i++;
      while (i < s.length && /[;|&]/.test(s[i])) i++;
      continue;
    }
    if (c === "(" || c === ")" || (ps && (c === "{" || c === "}") && !word)) {
      endCommand();
      i++;
      continue;
    }
    if (c === ">" || c === "<") {
      if (word && /^\d+$/.test(word.text)) word = null;
      else endWord();
      if (!ps && s.startsWith("<<", i) && !s.startsWith("<<<", i)) {
        const m = HEREDOC.exec(s.slice(i));
        if (m) {
          heredocs.push({ delim: m[2] ?? m[3] ?? m[4], strip: m[1] === "-" });
          i += m[0].length;
          continue;
        }
      }
      i++;
      while (i < s.length && /[<>&|]/.test(s[i])) i++;
      continue;
    }
    if (c === "'") {
      startWord();
      let j = i + 1;
      while (j < s.length) {
        if (s[j] === "'") {
          if (ps && s[j + 1] === "'") {
            word.text += "'";
            j += 2;
            continue;
          }
          break;
        }
        word.text += s[j++];
      }
      i = j + 1;
      continue;
    }
    if (c === '"') {
      startWord();
      let j = i + 1;
      while (j < s.length && s[j] !== '"') {
        const d = s[j];
        if (d === esc && j + 1 < s.length) {
          const n = s[j + 1];
          if (ps) word.text += PS_ESCAPES[n] ?? n;
          else if ('$`"\\'.includes(n)) word.text += n;
          else if (n !== "\n") word.text += `\\${n}`;
          j += 2;
        } else if (d === "$") {
          j = expand(j);
        } else if (!ps && d === "`") {
          const end = s.indexOf("`", j + 1);
          nested.push(...shellCommands(s.slice(j + 1, end < 0 ? s.length : end), flavor, vars));
          word.dynamic = true;
          j = end < 0 ? s.length : end + 1;
        } else {
          word.text += d;
          j++;
        }
      }
      i = j + 1;
      continue;
    }
    if (c === esc) {
      startWord();
      const n = s[i + 1];
      if (n !== undefined && n !== "\n") word.text += ps ? (PS_ESCAPES[n] ?? n) : n;
      i += 2;
      continue;
    }
    if (c === "$") {
      startWord();
      i = expand(i);
      continue;
    }
    if (!ps && c === "`") {
      startWord();
      const end = s.indexOf("`", i + 1);
      nested.push(...shellCommands(s.slice(i + 1, end < 0 ? s.length : end), flavor, vars));
      word.dynamic = true;
      i = end < 0 ? s.length : end + 1;
      continue;
    }
    startWord();
    word.text += c;
    i++;
  }
  endCommand();
  return out;
}

/** Bash brace expansion, for judging names: .{env,x} -> [.env, .x]. */
export function expandBraces(text, limit = 64) {
  const m = /\{([^{}]*,[^{}]*)\}/.exec(text);
  if (!m) return [text];
  const out = [];
  for (const part of m[1].split(",")) {
    for (const t of expandBraces(text.slice(0, m.index) + part + text.slice(m.index + m[0].length), limit)) {
      if (out.length >= limit) return out;
      out.push(t);
    }
  }
  return out;
}

/** The program a command runs: its first word, without directory or .exe. */
export function programName(cmd) {
  const first = cmd.words[0]?.text || "";
  return first.replace(/\\/g, "/").split("/").pop().replace(/\.exe$/i, "").toLowerCase();
}

/**
 * A path as the filesystem will see it: a Windows alternate data stream
 * suffix (.env::$DATA, .env:stream) and trailing dots and spaces on the last
 * component (.env. or ".env ") removed, ~ expanded.
 */
export function normalisePath(p) {
  let t = String(p).replace(/\\/g, "/");
  t = t.replace(/^~(?=\/|$)/, os.homedir().replace(/\\/g, "/"));
  const cut = t.lastIndexOf("/");
  const dir = t.slice(0, cut + 1);
  let base = t.slice(cut + 1);
  const colon = base.indexOf(":");
  if (colon > 0 && !(cut < 0 && colon === 1 && /^[A-Za-z]:/.test(base))) base = base.slice(0, colon);
  const trimmed = base.replace(/[. ]+$/, "");
  if (trimmed && trimmed !== base && !/^\.+$/.test(base)) base = trimmed;
  return dir + base;
}

/** A glob pattern for one path component as an anchored, case-insensitive RegExp. */
export function globRegExp(pattern) {
  let re = "";
  for (let i = 0; i < pattern.length; i++) {
    const c = pattern[i];
    if (c === "*") re += "[^/]*";
    else if (c === "?") re += "[^/]";
    else if (c === "[") {
      const end = pattern.indexOf("]", i + 2);
      if (end < 0) re += "\\[";
      else {
        let body = pattern.slice(i + 1, end).replace(/\\/g, "\\\\");
        if (body[0] === "!") body = `^${body.slice(1)}`;
        re += `[${body}]`;
        i = end;
      }
    } else re += c.replace(/[.+^${}()|\\]/g, "\\$&");
  }
  return new RegExp(`^${re}$`, "i");
}

/** The real path of an existing file, through symlinks, junctions and 8.3 names. */
export function realPath(p) {
  try {
    return realpathSync.native(p);
  } catch {
    return null;
  }
}

export { existsSync, readdirSync };
