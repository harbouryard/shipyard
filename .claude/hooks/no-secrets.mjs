// PreToolUse: keep secrets and real personal data out of the session and repo.
//   1. Blocks reading or writing secret files: .env*, secrets folders, key
//      files, and folders that could hold customer data.
//   2. Blocks writing a secret value: private keys, credentials assigned to
//      literals, URLs with a password, long high-entropy tokens.
//   3. In data folders (eval cases, fixtures, lessons, ops), blocks email
//      addresses outside the reserved test domains (ADR 0005).

//
// Reads are judged on the file that would be opened, not on how the command
// spells it (review 2026-12-10, A-9): quotes, escapes and variables are
// resolved (lib.mjs shellCommands), Windows stream suffixes and trailing dots
// are removed, symlinks and junctions are followed to their target, and a glob
// is blocked when it could match a secret file's name or matches one on disk.
// .env.example is the one exemption: it holds names, never values.

import path from "node:path";
import {
  block,
  existsSync,
  expandBraces,
  globRegExp,
  newText,
  normalisePath,
  PROJECT_DIR,
  programName,
  readdirSync,
  readInput,
  realPath,
  relPath,
  shellCommands,
  targetPath,
} from "./lib.mjs";

const HOOK = "no-secrets";
const EXEMPT = new Set([".env.example"]);

const SECRET_FILE = [
  [/(^|\/)\.env(\.[^/]*)?$/i, "an environment file (.env*) holds secret values"],
  [/(^|\/)\.?secrets?(\/|$)/i, "a secrets folder holds secret values"],
  [/\.(pem|key|p12|pfx|jks|keystore)$/i, "a key file holds private key material"],
  [/(^|\/)(id_rsa|id_ed25519|id_ecdsa)[^/]*$/i, "an SSH key holds private key material"],
  [/(^|\/)credentials?(\.[^/]*)?$/i, "a credentials file holds secret values"],
  [
    /(^|\/)(customer[-_]?data|prod(uction)?[-_]?(data|dump|export)s?|dumps?|exports?)(\/|$)/i,
    "this folder could hold real customer data, which never enters the repo or the session (ADR 0005)",
  ],
  [/\.(dump|bak|sql\.gz)$/i, "a database dump could hold real customer data (ADR 0005)"],
];

const READ_INSTEAD =
  "do not open it. Refer to settings by variable name only (see ops/ for names and secret-manager references), and ask a human if a value is needed. Tests use invented values.";
const WRITE_INSTEAD =
  "never put a secret value in a file. Read it from an environment variable by name at runtime, keep only the name and a secret-manager reference in ops/, and use obvious placeholders (for example `<set-in-secret-manager>`) in docs and tests.";

// In a shell command every word is judged, including words that are not paths
// (messages, jq filters, `export`), so only names that are unmistakably secret
// files count there.
const SHELL_SECRET = [
  SECRET_FILE[0],
  [/(^|\/)\.?secrets?\/./i, "a secrets folder holds secret values"],
  [/(^|\/)[^/.][^/]*\.(pem|key|p12|pfx|jks|keystore)$/i, "a key file holds private key material"],
  SECRET_FILE[3],
  [/(^|\/)(\.aws\/credentials|credentials?\.(json|ya?ml|toml|ini|csv))$/i, "a credentials file holds secret values"],
];

// Names a glob is tested against, so `.en*`, `.e?v` or `*.p?m` is caught even
// where no such file exists yet (an earlier `cd` can change the directory).
const SECRET_NAMES = [
  ".env",
  ".env.local",
  ".env.development",
  ".env.production",
  ".env.staging",
  ".env.test",
  "id_rsa",
  "id_ed25519",
  "id_ecdsa",
  "server.pem",
  "server.key",
  "client.p12",
  "client.pfx",
  "app.jks",
  "app.keystore",
];

/** [path shown, why] when p names a secret file, else null. */
function secretName(p, rules) {
  if (!p) return null;
  const norm = normalisePath(p);
  const rel = relPath(norm) || norm;
  const base = rel.split("/").pop().toLowerCase();
  if (EXEMPT.has(base)) return null;
  for (const [re, why] of rules) if (re.test(rel)) return [rel, why];
  return null;
}

/** The file p reaches, by name and, when it exists, by its real target. */
function secretFile(p, cwd, rules) {
  const norm = normalisePath(p);
  const abs = path.resolve(cwd, norm);
  return secretName(norm, rules) || secretName(abs, rules) || secretName(realPath(abs), rules);
}

/** A glob that could match, or does match, a secret file. */
function secretGlob(pattern, cwd, rules, dotfiles) {
  const norm = normalisePath(pattern);
  const cut = norm.lastIndexOf("/");
  const dir = norm.slice(0, cut + 1);
  const base = norm.slice(cut + 1);
  const re = globRegExp(base);
  // A pattern with at least two literal characters is specific enough to be
  // judged by the names it could match; a bare * is judged by what is there.
  if (base.replace(/\[[^\]]*\]|[*?]/g, "").length >= 2) {
    const hit = SECRET_NAMES.find((name) => re.test(name));
    if (hit) return [`${norm} (it matches ${hit})`, secretName(hit, SECRET_FILE)[1]];
  }
  if (/[*?[]/.test(dir)) return null;
  let entries = [];
  try {
    entries = readdirSync(path.resolve(cwd, dir || "."));
  } catch {
    return null;
  }
  for (const entry of entries) {
    if (!dotfiles && entry.startsWith(".") && !base.startsWith(".")) continue;
    if (!re.test(entry)) continue;
    const found = secretFile(path.join(path.resolve(cwd, dir || "."), entry), cwd, rules);
    if (found) return found;
  }
  return null;
}

/** A shell word: a glob when it has wildcards, or a file whose name has them. */
function judge(text, cwd, rules, dotfiles) {
  if (!text) return null;
  if (!/[*?[]/.test(text)) return secretFile(text, cwd, rules);
  const literal = existsSync(path.resolve(cwd, normalisePath(text)));
  return secretGlob(text, cwd, rules, dotfiles) || (literal ? secretFile(text, cwd, rules) : null);
}

/** A file tool's path (taken literally) or a Grep/Glob pattern (`glob`). */
function checkSecretPath(p, verb, glob = false) {
  if (!p) return;
  const found = glob
    ? judge(String(p), PROJECT_DIR, SECRET_FILE, true)
    : secretFile(String(p), PROJECT_DIR, SECRET_FILE);
  if (found) block(HOOK, `${verb} ${found[0]}: ${found[1]}.`, READ_INSTEAD);
}

const CD = new Set(["cd", "pushd", "chdir", "set-location", "sl"]);

/** Every word of a shell command, and the path-like pieces inside each. */
function checkCommand(cmd, flavor, startCwd) {
  const dotfiles = flavor === "powershell"; // PowerShell wildcards match .files
  let cwd = startCwd;
  for (const c of shellCommands(cmd, flavor)) {
    const texts = [...c.words.map((w) => w.text), ...Object.values(c.assigns)];
    for (const text of texts) {
      for (const variant of expandBraces(text)) {
        const pieces = new Set([variant, ...variant.split(/[\s'"`(),;=<>|&]+/)]);
        for (const piece of pieces) {
          const found = judge(piece, cwd, SHELL_SECRET, dotfiles);
          if (found) block(HOOK, `This command reaches ${found[0]}: ${found[1]}.`, READ_INSTEAD);
        }
      }
    }
    const dir = c.words[1]?.text;
    if (CD.has(programName(c)) && dir && !c.words[1].dynamic) cwd = path.resolve(cwd, normalisePath(dir));
  }
}

const PLACEHOLDER =
  /example|placeholder|changeme|change-me|dummy|fake|sample|redacted|your[-_]|xxx|\*\*\*|<[^>]*>|\$\{|\{\{|\$[A-Z_]+|os\.environ|process\.env|getenv/i;

function entropy(s) {
  const counts = {};
  for (const c of s) counts[c] = (counts[c] || 0) + 1;
  return Object.values(counts).reduce((h, n) => {
    const p = n / s.length;
    return h - p * Math.log2(p);
  }, 0);
}

function findSecret(text) {
  if (/-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(text)) return "a private key block";
  const assign =
    /\b[\w-]*(secret|token|passw(or)?d|pwd|api[-_]?key|access[-_]?key|private[-_]?key|client[-_]?secret|auth[-_]?key)[\w-]*["']?\s*[:=]\s*["']([^"'\s]{8,})["']/gi;
  for (const m of text.matchAll(assign)) {
    if (!PLACEHOLDER.test(m[3])) return `a literal value assigned to \`${m[0].split(/[:=]/)[0].trim()}\``;
  }
  const url = /\b[a-z][a-z0-9+.-]*:\/\/([^\s/:@]+):([^\s/@]{3,})@([^\s/]+)/gi;
  for (const m of text.matchAll(url)) {
    if (!PLACEHOLDER.test(m[2]) && !/\.test\b|localhost|127\.0\.0\.1/.test(m[3])) {
      return "a URL with an embedded password";
    }
  }
  for (const m of text.matchAll(/[A-Za-z0-9_\-+/]{40,}={0,2}/g)) {
    const s = m[0];
    if (/[a-z]/.test(s) && /[A-Z]/.test(s) && /\d/.test(s) && entropy(s) > 4.5 && !PLACEHOLDER.test(s)) {
      return "a long high-entropy string that looks like a token or key";
    }
  }
  return null;
}

const DATA_DIR = /^(evals\/|lessons\/|ops\/)|(^|\/)fixtures\//;
const TEST_DOMAIN = /(^|\.)(example\.(test|com|org|net)|test|example|invalid|localhost)$/i;

function findRealEmail(text) {
  for (const m of text.matchAll(/[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)/g)) {
    if (!TEST_DOMAIN.test(m[1])) return m[0];
  }
  return null;
}

const input = readInput();
const tool = input.tool_name || "";
const t = input.tool_input || {};

if (tool === "Bash" || tool === "PowerShell") {
  const cwd = input.cwd || PROJECT_DIR;
  checkCommand(String(t.command || ""), tool === "PowerShell" ? "powershell" : "bash", cwd);
  process.exit(0);
}

if (tool === "Grep" || tool === "Glob") {
  checkSecretPath(t.path, "Searching");
  for (const pattern of [t.glob, tool === "Glob" ? t.pattern : null]) {
    if (!pattern) continue;
    const base = String(pattern).replace(/\\/g, "/").split("/").pop();
    if (base.replace(/\[[^\]]*\]|[*?]/g, "").length < 2) continue; // `**/*` lists names only
    for (const variant of expandBraces(String(pattern))) checkSecretPath(variant, "Searching", true);
  }
  process.exit(0);
}

const file = targetPath(input);
checkSecretPath(file, tool === "Read" ? "Reading" : "Writing");

if (tool !== "Read") {
  const rel = relPath(file) || "";
  const isLock = /(^|\/)(uv\.lock|pnpm-lock\.yaml|package-lock\.json)$/.test(rel);
  const text = newText(input);
  const secret = isLock ? null : findSecret(text);
  if (secret) block(HOOK, `the new text for ${rel || path.basename(file || "")} contains ${secret}.`, WRITE_INSTEAD);
  if (DATA_DIR.test(rel)) {
    const email = findRealEmail(text);
    if (email) {
      block(
        HOOK,
        `${rel} is a data file and ${email} is not on a reserved test domain; it could be a real person (ADR 0005).`,
        "use invented records with addresses at example.test, for example ada@example.test.",
      );
    }
  }
}
process.exit(0);
