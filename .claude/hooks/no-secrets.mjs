// PreToolUse: keep secrets and real personal data out of the session and repo.
//   1. Blocks reading or writing secret files: .env*, secrets folders, key
//      files, and folders that could hold customer data.
//   2. Blocks writing a secret value: private keys, credentials assigned to
//      literals, URLs with a password, long high-entropy tokens.
//   3. In data folders (eval cases, fixtures, lessons, ops), blocks email
//      addresses outside the reserved test domains (ADR 0005).

import path from "node:path";
import { block, newText, readInput, relPath, targetPath } from "./lib.mjs";

const HOOK = "no-secrets";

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

function checkSecretPath(p, verb) {
  if (!p) return;
  const norm = String(p).replace(/\\/g, "/");
  const rel = relPath(norm) || norm;
  for (const [re, why] of SECRET_FILE) {
    if (re.test(rel)) block(HOOK, `${verb} ${rel}: ${why}.`, READ_INSTEAD);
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
  const cmd = String(t.command || "");
  const token = /(^|[\s"'=<(/\\])(\.env(\.[\w.-]+)?|\.?secrets?[/\\][^\s"']*)(?=$|[\s"';|&)>])/i;
  const m = cmd.match(token);
  if (m) checkSecretPath(m[2], "This command reaches");
  process.exit(0);
}

if (tool === "Grep" || tool === "Glob") {
  checkSecretPath(t.path, "Searching");
  checkSecretPath(t.glob, "Searching");
  checkSecretPath(t.pattern && tool === "Glob" ? t.pattern : null, "Searching");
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
