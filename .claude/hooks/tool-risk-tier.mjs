// PreToolUse: no tool is added without a declared risk tier (tools/README.md).
// For Python files under tools/src/ it checks the file as it will be after
// the edit:
//   - every ToolSpec(...) passes risk_tier="read" | "write" | "irreversible";
//   - a tool module (one that defines a *Input model) states its tier in the
//     module docstring: "risk tier `read`" and so on.

import { block, readInput, relPath, resultingContent, targetPath } from "./lib.mjs";

const HOOK = "tool-risk-tier";
const TIERS = ["read", "write", "irreversible"];
const TIER_HELP =
  "use `read` for no side effects, `write` for changes we can undo, `irreversible` for anything that reaches people or systems outside ours and cannot be recalled; if unsure, pick the higher tier.";

const input = readInput();
const rel = relPath(targetPath(input));
if (!rel || !/^tools\/src\/.+\.py$/.test(rel) || /\/fixtures\//.test(rel)) process.exit(0);

const text = resultingContent(input);

// Every ToolSpec( call, up to its matching close paren.
let i = text.indexOf("ToolSpec(");
while (i !== -1) {
  let depth = 0;
  let j = i + "ToolSpec".length;
  for (; j < text.length; j++) {
    if (text[j] === "(") depth++;
    else if (text[j] === ")" && --depth === 0) break;
  }
  const call = text.slice(i, j + 1);
  const name = (call.match(/name\s*=\s*["']([^"']+)["']/) || [])[1] || "a tool";
  const tier = (call.match(/risk_tier\s*=\s*["']([^"']*)["']/) || [])[1];
  if (tier === undefined) {
    block(
      HOOK,
      `the ToolSpec for ${name} in ${rel} has no risk_tier. Every tool declares one, and before_tool_call gates on it.`,
      `add risk_tier="read" | "write" | "irreversible" to the ToolSpec, with a comment saying why: ${TIER_HELP}`,
    );
  }
  if (!TIERS.includes(tier)) {
    block(HOOK, `the ToolSpec for ${name} in ${rel} has risk_tier="${tier}", which is not a tier.`, TIER_HELP);
  }
  i = text.indexOf("ToolSpec(", j);
}

// A tool module declares its tier up front, like the reference tools do.
const isToolModule = /^class\s+\w+Input\s*\(\s*BaseModel\s*\)/m.test(text);
if (isToolModule) {
  const doc = (text.match(/^\s*(?:"""|''')([\s\S]*?)(?:"""|''')/) || [])[1] || "";
  const m = doc.match(/risk tier\s+`?(\w+)`?/i);
  if (!m || !TIERS.includes(m[1])) {
    block(
      HOOK,
      `${rel} defines a tool input model but its module docstring declares no risk tier.`,
      `start the module with a docstring such as """Tool N, risk tier \`read\`: what it does.""", give its ToolSpec the same risk_tier in the registry, and ${TIER_HELP}`,
    );
  }
}
process.exit(0);
