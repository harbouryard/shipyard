// PostToolUse: format the file just written with the repo's own formatters,
// so the format stage of `make verify` stays green. Python goes through ruff
// from the project environment; web/ and contracts/ts/ go through biome.
// It never formats generated/ (only `make contracts` writes there).

import { existsSync, readdirSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { PROJECT_DIR, readInput, relPath, targetPath } from "./lib.mjs";

const win = process.platform === "win32";
const rel = relPath(targetPath(readInput()));
if (!rel || /(^|\/)generated\//.test(rel) || !existsSync(path.join(PROJECT_DIR, rel))) {
  process.exit(0);
}

let cmd = null;
if (/\.pyi?$/.test(rel)) {
  const ruff = path.join(PROJECT_DIR, ".venv", win ? "Scripts/ruff.exe" : "bin/ruff");
  cmd = existsSync(ruff) ? [ruff, ["format", "--quiet", rel]] : "ruff";
} else if (/^(web|contracts\/ts)\/.+\.(ts|tsx|js|jsx|mjs|cjs|json|jsonc|css)$/.test(rel)) {
  const biome = nativeBiome() || path.join(PROJECT_DIR, "node_modules", ".bin", win ? "biome.cmd" : "biome");
  cmd = existsSync(biome) ? [biome, ["format", "--write", rel]] : "biome";
}
if (cmd === null) process.exit(0);

// The platform binary that the biome package ships. Calling it directly skips
// the node and cmd shims, which take seconds to start on some systems.
function nativeBiome() {
  const store = path.join(PROJECT_DIR, "node_modules", ".pnpm");
  const exe = win ? "biome.exe" : "biome";
  try {
    for (const d of readdirSync(store)) {
      if (!d.startsWith(`@biomejs+cli-${process.platform}-${process.arch}@`)) continue;
      const p = path.join(store, d, "node_modules", "@biomejs", `cli-${process.platform}-${process.arch}`, exe);
      if (existsSync(p)) return p;
    }
  } catch {}
  return null;
}

if (typeof cmd === "string") {
  process.stderr.write(
    `format-changed-file: ${cmd} is not installed, so ${rel} was not formatted. Run \`make setup\`, then \`make verify\`.\n`,
  );
  process.exit(0);
}

const [bin, args] = cmd;
const r = spawnSync(win && bin.endsWith(".cmd") ? `"${bin}"` : bin, args, {
  cwd: PROJECT_DIR,
  encoding: "utf8",
  shell: win && bin.endsWith(".cmd"),
  timeout: 4000,
});
if (r.status !== 0) {
  process.stderr.write(
    `format-changed-file: could not format ${rel}.\nWhy: ${(r.stderr || r.stdout || String(r.error || "timed out")).trim().slice(0, 600)}\nDo this instead: fix the syntax error above; the format stage of \`make verify\` will fail until the file parses.\n`,
  );
  process.exit(2);
}
process.exit(0);
