// PreToolUse: nothing under a generated/ folder is edited by hand.
// The only writer is `make contracts`, which regenerates it from the models.

import { block, readInput, relPath, targetPath } from "./lib.mjs";

const HOOK = "protect-generated";
const WHY =
  "files under generated/ are written only by `make contracts` from the Pydantic models (contracts/README.md); a hand edit drifts and fails `make verify`.";
const INSTEAD =
  "edit the model under contracts/src/, run `make contracts`, and commit the model and generated/ together.";

const input = readInput();
const tool = input.tool_name || "";

if (tool === "Bash" || tool === "PowerShell") {
  const cmd = String(input.tool_input?.command || "");
  const gen = String.raw`(^|[\s"'=/\\])[^\s"']*generated[/\\]`;
  const redirect = new RegExp(String.raw`>{1,2}\s*["']?[^\s"'|;&]*generated[/\\]`);
  const writer =
    /^\s*(sudo\s+)?(tee|rm|mv|cp|del|truncate|Set-Content|Out-File|Add-Content|Remove-Item|Move-Item|Copy-Item|New-Item)\b|^\s*sed\s+(-\w+\s+)*-i|^\s*git\s+(checkout|restore)\b/i;
  // Look at each simple command on its own, so an unrelated redirect elsewhere
  // in a pipeline is not mistaken for a write to generated/.
  for (const seg of cmd.split(/&&|\|\||[;|\n]/)) {
    if (redirect.test(seg) || (writer.test(seg) && new RegExp(gen).test(seg))) {
      block(HOOK, `this command writes to generated/: ${seg.trim().slice(0, 120)}`, INSTEAD);
    }
  }
  process.exit(0);
}

const rel = relPath(targetPath(input));
if (rel && /(^|\/)generated\//.test(rel)) {
  block(HOOK, `${rel} is a generated file; ${WHY}`, INSTEAD);
}
process.exit(0);
