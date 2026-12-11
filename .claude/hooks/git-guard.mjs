// PreToolUse (Bash, PowerShell): no route around the secret scan, to main, or
// to approving and merging pull requests (review 2026-12-10: B-1, A-18).
//
// Judged on what git and GitHub would do, not on how the command is spelled:
//   1. Before any git command that runs client hooks (commit, merge, rebase,
//      am, cherry-pick, revert, pull, push), the effective core.hooksPath must
//      be .githooks. However it was changed (git config, an edit to
//      .git/config, a script), the state is what is checked.
//   2. Options that skip or redirect hooks: --no-verify and its
//      abbreviations, commit -n (also inside -anm), -c/--config-env setting
//      core.hooksPath or an alias, GIT_CONFIG_*, HOME, USERPROFILE or
//      XDG_CONFIG_HOME set for git, and git config writing core.hooksPath.
//      Aliases are resolved from git's own config first.
//   3. A push whose destination is the default branch, by any refspec,
//      --all/--mirror, or a bare push that git would send there (@{push}).
//      .githooks/pre-push refuses the same on the refs git actually sends.
//   4. gh pr merge, gh pr review --approve, and the same through gh api,
//      GraphQL, curl or Invoke-RestMethod; writes to branch protection,
//      rulesets or the default branch ref; gh auth token/switch/login/refresh/
//      setup-git and git credential, which would hand over a person's token.
// The server is the final gate: branch protection with last-push approval
// and an agent identity outside every CODEOWNERS team (docs/agent-identity.md,
// scripts/check_repo_settings.py).

import { execFileSync } from "node:child_process";
import path from "node:path";
import { block, PROJECT_DIR, programName, readInput, shellCommands } from "./lib.mjs";

const HOOK = "git-guard";

const SCAN = "the pre-commit and pre-push hooks scan for secrets with the pinned gitleaks (ADR 0008); skipping or redirecting them lets a secret reach GitHub, where it is public before CI flags it.";
const SCAN_INSTEAD =
  "run the command without that option or setting. If the scan flags a deliberate synthetic value, add a narrow, commented allowlist entry to .gitleaks.toml and get it reviewed. If hooksPath is wrong, run `make setup`.";
const MAIN =
  "changes reach the default branch only through a pull request that a code owner approves (CLAUDE.md, branch protection); an agent never pushes to it or approves or merges a pull request.";
const MAIN_INSTEAD =
  "push your own branch (`git push -u origin <branch>`), open a pull request with `gh pr create`, and leave approval and merging to a human code owner.";
const TOKEN =
  "this would give the session a person's GitHub token, which can approve and merge as a code owner (A-18).";
const TOKEN_INSTEAD = "use the credentials the session already has; ask a human if a different identity is needed.";

const HOOK_RUNNERS = new Set(["commit", "merge", "rebase", "am", "cherry-pick", "revert", "pull", "push"]);
const BUILTIN = new Set(
  (
    "add am apply archive bisect blame branch bundle cat-file check-ignore checkout cherry cherry-pick clean " +
    "clone commit commit-tree config count-objects credential describe diff diff-tree difftool fetch " +
    "for-each-ref format-patch fsck gc grep help init log ls-files ls-remote ls-tree merge merge-base " +
    "mergetool mv name-rev notes pull push range-diff rebase reflog remote repack replace reset restore " +
    "rev-list rev-parse revert rm shortlog show show-branch show-ref sparse-checkout stash status " +
    "submodule switch symbolic-ref tag update-index update-ref var verify-commit version whatchanged worktree"
  ).split(" "),
);
// git options that take the next word as their value.
const GIT_GLOBAL_VALUE = new Set(["-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--super-prefix", "--exec-path", "--attr-source", "--list-cmds"]);
const COMMIT_VALUE_LONG = [
  "--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date",
  "--fixup", "--squash", "--trailer", "--cleanup", "--pathspec-from-file",
];
const COMMIT_VALUE_SHORT = new Set(["m", "F", "C", "c", "t"]);
const PUSH_VALUE = new Set(["--repo", "--receive-pack", "--exec", "-o", "--push-option"]);
const GIT_ENV = /^(GIT_CONFIG\w*|HOME|USERPROFILE|XDG_CONFIG_HOME|GIT_EXEC_PATH|GIT_TEMPLATE_DIR)$/i;
const NO_VERIFY = /^--no-ve[a-z]*(=.*)?$/;
const WRAPPERS = new Set(["sudo", "command", "exec", "nohup", "time", "env", "xargs", "&", "."]);

function git(cwd, ...args) {
  try {
    return execFileSync("git", ["-C", cwd, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"], timeout: 4000 }).trim();
  } catch {
    return null;
  }
}

function defaultBranches(cwd, remote) {
  const names = new Set(["main"]);
  const head = git(cwd, "symbolic-ref", "--short", `refs/remotes/${remote || "origin"}/HEAD`);
  if (head) names.add(head.slice(head.indexOf("/") + 1));
  return names;
}

/** Block unless git would run the hooks in .githooks. */
function requireHooksPath(cwd) {
  const top = git(cwd, "rev-parse", "--show-toplevel");
  if (!top) return; // not a repository: git will refuse on its own
  const value = git(cwd, "config", "--get", "core.hooksPath");
  const want = path.resolve(top, ".githooks");
  const same = (a, b) => (process.platform === "win32" ? a.toLowerCase() === b.toLowerCase() : a === b);
  if (!value || !same(path.resolve(top, value), want)) {
    block(
      HOOK,
      `core.hooksPath is ${value ? `\`${value}\`` : "not set"}, not .githooks, so this git command would skip the secret scan; ${SCAN}`,
      "run `make setup` (it sets core.hooksPath=.githooks), check with `git config --get core.hooksPath`, then run the command again.",
    );
  }
}

/** Split an alias's text into words, as git does (no shell). */
function aliasWords(text) {
  return (shellCommands(text, "bash")[0]?.words || []).map((w) => ({ text: w.text, dynamic: w.dynamic }));
}

function checkCommit(args) {
  for (let i = 0; i < args.length; i++) {
    const a = args[i].text;
    if (a === "--") return;
    if (args[i].dynamic) {
      block(HOOK, "an option of this `git commit` is only known when the command runs, so it could be --no-verify.", "spell every option literally; a message can come from `-F <file>`.");
    }
    if (a.startsWith("--")) {
      if (!a.includes("=") && COMMIT_VALUE_LONG.some((o) => a.length >= 4 && o.startsWith(a))) i++;
      continue;
    }
    if (/^-[A-Za-z]/.test(a)) {
      for (let k = 1; k < a.length; k++) {
        if (a[k] === "n") block(HOOK, `\`git commit ${a}\` includes -n, which is --no-verify: ${SCAN}`, SCAN_INSTEAD);
        if (COMMIT_VALUE_SHORT.has(a[k])) {
          if (k === a.length - 1) i++;
          break;
        }
        if (a[k] === "S" || a[k] === "u") break; // optional value, attached
      }
    }
  }
}

function checkConfig(args) {
  const texts = args.map((a) => a.text.toLowerCase());
  const touches = texts.some((t) => t.includes("core.hookspath"));
  const reads = texts.some((t) => /^--(get|get-all|get-regexp|list|show-origin|show-scope)$|^-l$/.test(t)) || ["get", "list"].includes(texts[0]);
  if (touches && !reads) {
    block(HOOK, `this changes core.hooksPath, which decides whether the secret scan runs; ${SCAN}`, "leave core.hooksPath as .githooks (`make setup` sets it).");
  }
  if (texts.some((t) => t === "--edit" || t === "-e")) {
    block(HOOK, "`git config --edit` can change core.hooksPath unseen.", "set one key at a time with `git config <key> <value>`.");
  }
}

function checkPush(args, cwd) {
  const positional = [];
  let deleting = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i].text;
    if (a === "--all" || a === "--mirror" || a === "--branches") {
      block(HOOK, `\`git push ${a}\` also pushes the default branch; ${MAIN}`, MAIN_INSTEAD);
    }
    if (a === "-d" || a === "--delete") deleting = true;
    if (PUSH_VALUE.has(a)) {
      i++;
      continue;
    }
    if (!a.startsWith("-")) positional.push(args[i]);
  }
  const [remote, ...refspecs] = positional;
  const protectedNames = defaultBranches(cwd, remote?.text);
  const current = () => git(cwd, "symbolic-ref", "--short", "HEAD");
  const isProtected = (dst) => protectedNames.has(dst.replace(/^refs\/heads\//, ""));

  if (refspecs.length === 0) {
    // A bare push: ask git where the current branch would go.
    const target = git(cwd, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{push}");
    const mode = git(cwd, "config", "--get", "push.default");
    if ((target && isProtected(target.slice(target.indexOf("/") + 1))) || mode === "matching") {
      block(HOOK, `this push would update ${target || "every matching branch"} on the remote; ${MAIN}`, MAIN_INSTEAD);
    }
    return;
  }
  for (const spec of refspecs) {
    if (spec.dynamic) block(HOOK, "a refspec of this push is only known when it runs, so it could be the default branch.", "spell the destination branch literally.");
    const s = spec.text.replace(/^\+/, "");
    let dst = s.includes(":") ? s.slice(s.lastIndexOf(":") + 1) : s;
    if (!s.includes(":") && !deleting && (dst === "HEAD" || dst === "@")) dst = current() || dst;
    if (dst && isProtected(dst)) {
      block(HOOK, `\`${spec.text}\` would ${deleting || s.startsWith(":") ? "delete" : "update"} ${dst} on the remote; ${MAIN}`, MAIN_INSTEAD);
    }
  }
}

function checkGit(words, assigns, cwd, depth = 0) {
  if (depth > 5) block(HOOK, "this git alias expands too deeply to judge.", "run the git commands directly.");
  for (const name of Object.keys(assigns)) {
    if (GIT_ENV.test(name)) {
      block(HOOK, `${name} is set for git, which can point it at other config and other hooks; ${SCAN}`, SCAN_INSTEAD);
    }
  }
  let i = 1;
  for (; i < words.length; i++) {
    const a = words[i].text;
    if (!a.startsWith("-")) break;
    const [flag, attached] = a.includes("=") ? [a.slice(0, a.indexOf("=")), a.slice(a.indexOf("=") + 1)] : [a, null];
    const value = attached ?? (GIT_GLOBAL_VALUE.has(flag) ? words[++i]?.text || "" : null);
    if (flag === "-C" && value) cwd = path.resolve(cwd, value);
    if ((flag === "-c" || flag === "--config-env") && value) {
      const keyName = value.split("=")[0].toLowerCase();
      if (keyName === "core.hookspath" || keyName.startsWith("alias.")) {
        block(HOOK, `\`git ${flag} ${value}\` overrides ${keyName} for this command; ${SCAN}`, SCAN_INSTEAD);
      }
    }
  }
  const sub = words[i]?.text;
  if (!sub) return;
  const args = words.slice(i + 1);

  if (!BUILTIN.has(sub) && !sub.startsWith("credential")) {
    const alias = git(cwd, "config", "--get", `alias.${sub}`);
    if (alias) {
      if (alias.startsWith("!")) {
        checkShell(alias.slice(1), "bash", cwd, depth + 1);
        return;
      }
      checkGit([words[0], ...aliasWords(alias), ...args], {}, cwd, depth + 1);
      return;
    }
  }
  if (sub.startsWith("credential")) block(HOOK, `\`git ${sub}\` reads or stores a person's credentials; ${TOKEN}`, TOKEN_INSTEAD);

  const end = args.findIndex((a) => a.text === "--");
  for (const a of end < 0 ? args : args.slice(0, end)) {
    if (NO_VERIFY.test(a.text)) block(HOOK, `\`git ${sub} ${a.text}\` skips the git hooks; ${SCAN}`, SCAN_INSTEAD);
  }
  if (sub === "commit") checkCommit(args);
  if (sub === "config") checkConfig(args);
  if (sub === "push") checkPush(args, cwd);
  if (HOOK_RUNNERS.has(sub)) requireHooksPath(cwd);
}

// --- GitHub -------------------------------------------------------------------

/** Why an API call approves, merges or loosens protection, or null. */
function githubWrite(method, endpoint, body, hasBody) {
  const p = endpoint.replace(/^https?:\/\/api\.github\.com/i, "").replace(/^\/+/, "").split("?")[0];
  const m = method.toUpperCase();
  const write = m !== "GET" && m !== "HEAD";
  if (p === "graphql" || /\/graphql$/.test(p)) {
    if (/\b(mergePullRequest|enablePullRequestAutoMerge|mergeBranch|approvePullRequest\w*)\b/.test(body)) return "a GraphQL mutation that merges a pull request";
    if (/\b(addPullRequestReview|submitPullRequestReview)\b/.test(body) && /\bAPPROVE\b/i.test(body)) return "a GraphQL mutation that approves a pull request";
    if (/\b(updateBranchProtectionRule|deleteBranchProtectionRule|updateRepositoryRuleset|deleteRepositoryRuleset)\b/.test(body)) return "a GraphQL mutation that changes branch protection";
    return null;
  }
  if (!write) return null;
  if (/\/pulls\/\d+\/merge$/.test(p)) return "merging a pull request through the API";
  if (/\/pulls\/\d+\/reviews(\/\d+\/events)?$/.test(p) && (!hasBody || /approve/i.test(body))) return "approving a pull request through the API";
  if (/\/branches\/[^/]+\/protection(\/|$)/.test(p)) return "changing branch protection";
  if (/\/rulesets(\/|$)/.test(p)) return "changing a ruleset";
  if (/\/git\/refs\/heads\/(main|master)$/.test(p) || /\/merges$/.test(p)) return "updating the default branch directly";
  return null;
}

function checkGh(words) {
  const args = [];
  for (let i = 1; i < words.length; i++) {
    const a = words[i].text;
    if (a === "-R" || a === "--repo" || a === "--hostname") {
      i++;
      continue;
    }
    if (/^--(repo|hostname)=/.test(a)) continue;
    args.push(a);
  }
  const [group, action] = args;
  if (group === "pr" && action === "merge") block(HOOK, `\`gh pr merge\`: ${MAIN}`, MAIN_INSTEAD);
  if (group === "pr" && action === "review") {
    const rest = args.slice(2);
    for (let i = 0; i < rest.length; i++) {
      const a = rest[i];
      if (/^--approve(=.*)?$/.test(a) && a !== "--approve=false") block(HOOK, `\`gh pr review --approve\`: ${MAIN}`, MAIN_INSTEAD);
      if (/^--(body|body-file)$/.test(a)) i++;
      if (/^-[A-Za-z]+$/.test(a)) {
        for (const ch of a.slice(1)) {
          if (ch === "a") block(HOOK, `\`gh pr review ${a}\` approves: ${MAIN}`, MAIN_INSTEAD);
          if (ch === "b" || ch === "F") {
            i++;
            break;
          }
        }
      }
    }
  }
  if (group === "auth" && /^(token|switch|login|refresh|setup-git)$/.test(action || "")) {
    block(HOOK, `\`gh auth ${action}\`: ${TOKEN}`, TOKEN_INSTEAD);
  }
  if (group === "api") {
    let method = null;
    let endpoint = null;
    const fields = [];
    let input = false;
    const rest = args.slice(1);
    for (let i = 0; i < rest.length; i++) {
      const a = rest[i];
      const [flag, attached] = a.startsWith("--") && a.includes("=") ? [a.slice(0, a.indexOf("=")), a.slice(a.indexOf("=") + 1)] : [a, null];
      const value = () => attached ?? rest[++i] ?? "";
      if (flag === "-X" || flag === "--method") method = value();
      else if (["-f", "-F", "--field", "--raw-field"].includes(flag)) fields.push(value());
      else if (flag === "--input") {
        value();
        input = true;
      } else if (["-H", "--header", "-q", "--jq", "-t", "--template", "-p", "--preview", "--cache"].includes(flag)) value();
      else if (!a.startsWith("-") && endpoint === null) endpoint = a;
    }
    if (!endpoint) return;
    method = method || (fields.length || input ? "POST" : "GET");
    const why = githubWrite(method, endpoint, fields.join("\n"), fields.length > 0 && !input);
    if (why) block(HOOK, `this gh api call is ${why}; ${MAIN}`, MAIN_INSTEAD);
  }
}

/** curl, wget, Invoke-RestMethod or Invoke-WebRequest against api.github.com. */
function checkHttp(words, program) {
  const texts = words.map((w) => w.text);
  const url = texts.find((t) => /^https?:\/\/api\.github\.com\//i.test(t));
  if (!url) return;
  let method = null;
  const data = [];
  for (let i = 1; i < texts.length; i++) {
    const t = texts[i];
    if (/^(-X|--request|-Method)$/i.test(t)) method = texts[++i] || "";
    else if (/^--request=/.test(t)) method = t.split("=")[1];
    else if (/^(-d|--data(-raw|-binary|-urlencode)?|--json|-Body|-F|--form)$/i.test(t)) data.push(texts[++i] || "");
  }
  method = method || (data.length ? "POST" : "GET");
  const body = data.join("\n");
  const why = githubWrite(method, url, body, data.length > 0 && !data.some((d) => d.startsWith("@")));
  if (why) block(HOOK, `this ${program} call is ${why}; ${MAIN}`, MAIN_INSTEAD);
}

const CD = new Set(["cd", "pushd", "chdir", "set-location", "sl"]);
const HTTP = new Set(["curl", "wget", "invoke-restmethod", "irm", "invoke-webrequest", "iwr"]);

function checkShell(command, flavor, startCwd, depth = 0) {
  let cwd = startCwd;
  const commands = shellCommands(command, flavor);
  const envSet = {};
  for (const c of commands) Object.assign(envSet, c.assigns);
  for (const c of commands) {
    let words = c.words;
    while (words.length && WRAPPERS.has(programName({ words }))) {
      words = words.slice(1);
      while (words.length && /^-|^[A-Za-z_]\w*=/.test(words[0].text)) words = words.slice(1);
    }
    const program = programName({ words });
    if (program === "git") checkGit(words, envSet, cwd, depth);
    else if (program === "gh") checkGh(words);
    else if (HTTP.has(program)) checkHttp(words, program);
    if (CD.has(program) && words[1] && !words[1].dynamic) cwd = path.resolve(cwd, words[1].text);
  }
}

const input = readInput();
const tool = input.tool_name || "";
if (tool === "Bash" || tool === "PowerShell") {
  checkShell(String(input.tool_input?.command || ""), tool === "PowerShell" ? "powershell" : "bash", input.cwd || PROJECT_DIR);
}
process.exit(0);
