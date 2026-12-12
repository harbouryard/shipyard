"""Pull request rules: what a PR may change in one go (review 2026-12-10).

    python scripts/pr_rules.py --base REV --head REV
                               [--label-events FILE --pushed-at ISO]
    python scripts/pr_rules.py --local [--base REV] [--head REV]

Compares ``base...head`` (what the PR changes since it left main) and fails
when:

- evals-with-judged-code (A-13): the diff touches evals/ and code the evals
  judge (agent-api, tools, contracts, web; Markdown docs excluded, but not
  Markdown under fixtures/, which the code loads as data). Paths
  are compared in lower case. No label passes this rule.
- claude-settings-loosened (B-4): .claude/settings.json's deny, ask or hooks
  entries are not a superset of main's, or it turns hooks or permission
  prompts off (disableAllHooks, a looser defaultMode).
- guardrail-file-changed (B-4): an existing file under .claude/hooks/ or
  .githooks/, or one of this check's own files, is changed, deleted or loses
  its mode. Whether a change weakens a hook cannot be read from its text, so
  every change counts.
- accepted-adr-edited (B-8): an ADR accepted on main changes beyond its status
  line, is deleted, or leaves Accepted for anything but "Superseded by NNNN"
  or "Deprecated". No label passes this rule.
- spec-not-approved (A-3): the diff touches judged code (as above) and no
  commit in base..head carries a ``Spec: specs/<id>`` trailer naming a folder
  whose spec.md says ``status: approved`` and which has a plan.md, both read
  on base. A spec added or approved in the same PR does not count: it must
  be reviewed and merged first (ADR 0015). No label passes this rule; with
  --local it prints a notice, since a branch may cite a spec still in review.

The two B-4 rules pass with the platform-approved label when a login listed
in main's .github/platform-owners added it after the last push (--pushed-at)
and it was not removed since. --label-events is a JSON list shaped like
GitHub's issue events. With --local (make verify) there are no labels: those
rules print a notice instead of failing, and CI decides. --local without
--base compares HEAD with VERIFY_BASE, origin/main or main, and skips when
none is there (a shallow CI checkout: the pr rules job checks the PR).

The head is read as data only: git diff and git show, never executed. CI runs
main's copy of this file (.github/workflows/pr-rules.yml).

Exit status: 0 every rule passes, 1 a rule fails, 2 the repository could not
be read. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

LABEL = "platform-approved"
OWNERS_FILE = ".github/platform-owners"
SETTINGS = ".claude/settings.json"

JUDGED_DIRS = ("agent-api/", "tools/", "contracts/", "web/")
DOC_SUFFIXES = (".md", ".md.jinja")
GUARDRAIL_DIRS = (".claude/hooks/", ".githooks/")
GUARDRAIL_FILES = (
    "scripts/pr_rules.py",
    ".github/workflows/pr-rules.yml",
    OWNERS_FILE,
)
ADR = re.compile(r"^docs/adr/[^/]+\.md$")
SPEC_REF = re.compile(r"^specs/[a-z0-9][a-z0-9-]*$")
SPEC_STATUS = re.compile(r"^status:[ \t]*(\S*)[ \t]*$", re.M)
STATUS_LINE = re.compile(r"^- Status:[ \t]*(.*?)[ \t]*$", re.M)
STATUS_AFTER_ACCEPTED = re.compile(r"^(Accepted|Superseded by \d{4}|Deprecated)$")
# Modes that keep permission prompts on. Anything else skips some of them.
SAFE_MODES = (None, "default", "plan")
ABSENT = "0" * 40


class ReadError(Exception):
    """The repository could not be read."""


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise ReadError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def show(rev: str, path: str) -> str | None:
    """A file's text at rev, or None when it does not exist there."""
    done = subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return done.stdout if done.returncode == 0 else None


@dataclass
class Change:
    path: str
    old_mode: str
    new_mode: str
    old_blob: str
    new_blob: str

    @property
    def existed(self) -> bool:
        return self.old_mode != "000000"

    @property
    def deleted(self) -> bool:
        return self.new_mode == "000000"


def changes(merge_base: str, head: str) -> list[Change]:
    """Every path the PR adds, changes or deletes. Renames are a delete and an
    add, so both names are judged."""
    raw = git(
        "diff", "--raw", "--no-renames", "--no-abbrev", "-z", merge_base, head
    ).split("\0")
    out: list[Change] = []
    for meta, path in zip(raw[0::2], raw[1::2], strict=False):
        if not meta.startswith(":"):
            continue
        old_mode, new_mode, old_blob, new_blob, _status = meta[1:].split()
        out.append(Change(path, old_mode, new_mode, old_blob, new_blob))
    return out


@dataclass
class Failure:
    rule: str
    statement: str
    files: list[str]
    split: str
    why: list[str] = field(default_factory=list)
    label_can_pass: bool = False
    notice_locally: bool = False


# --- the rules ---------------------------------------------------------------


def is_evals(path: str) -> bool:
    return path.lower().startswith("evals/")


def is_doc(low: str) -> bool:
    """Markdown that documents a package. Markdown under a fixtures/ folder is
    data the code loads (tools/.../fixtures/memo-007.md feeds the injection
    eval), so it is judged code, not a doc."""
    return low.endswith(DOC_SUFFIXES) and "/fixtures/" not in low


def is_judged(path: str) -> bool:
    low = path.lower()
    return low.startswith(JUDGED_DIRS) and not is_doc(low)


def evals_with_judged_code(diff: list[Change]) -> Failure | None:
    evals = [c.path for c in diff if is_evals(c.path)]
    judged = [c.path for c in diff if is_judged(c.path)]
    if not (evals and judged):
        return None
    return Failure(
        "evals-with-judged-code",
        "evals never change in the same pull request as the code they judge"
        " (evals/README.md); an eval that moves with the code it scores can be"
        " bent to pass it",
        evals + judged,
        "move the evals/ changes to their own branch off main"
        " (git switch -c <evals-branch> origin/main, then"
        " git checkout <this-branch> -- <the evals/ paths>), remove them from"
        " this branch, and open that as a separate pull request that lands"
        " before or after this one",
        [f"evals: {', '.join(evals)}", f"judged code: {', '.join(judged)}"],
    )


def hook_pairs(settings: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(event, tool, command) for every hook; tool '*' when the matcher is empty."""
    pairs = []
    hooks = settings.get("hooks") or {}
    for event, entries in hooks.items() if isinstance(hooks, dict) else []:
        for entry in entries or []:
            matcher = str(entry.get("matcher") or "*")
            tools = [t.strip() for t in matcher.split("|") if t.strip()] or ["*"]
            for hook in entry.get("hooks") or []:
                for tool in tools:
                    pairs.append((event, tool, str(hook.get("command", ""))))
    return pairs


def covered(pair: tuple[str, str, str], head: list[tuple[str, str, str]]) -> bool:
    event, tool, command = pair
    return any(e == event and c == command and t in (tool, "*") for e, t, c in head)


def permission_list(settings: dict[str, Any], key: str) -> list[str]:
    perms = settings.get("permissions") or {}
    value = perms.get(key) if isinstance(perms, dict) else None
    return [str(v) for v in value] if isinstance(value, list) else []


def default_mode(settings: dict[str, Any]) -> Any:
    perms = settings.get("permissions") or {}
    return perms.get("defaultMode") if isinstance(perms, dict) else None


def settings_loosened(diff: list[Change], merge_base: str, head: str) -> Failure | None:
    if not any(c.path == SETTINGS for c in diff):
        return None
    base_text = show(merge_base, SETTINGS)
    if base_text is None:
        return None  # nothing to loosen yet
    base = json.loads(base_text)
    why: list[str] = []
    head_text = show(head, SETTINGS)
    if head_text is None:
        why.append(f"{SETTINGS} is deleted")
    else:
        try:
            new = json.loads(head_text)
            if not isinstance(new, dict):
                raise ValueError("not a JSON object")
        except ValueError as error:
            why.append(f"{SETTINGS} is not valid JSON ({error})")
        else:
            for key in ("deny", "ask"):
                for rule in permission_list(base, key):
                    if rule not in permission_list(new, key):
                        why.append(f"permissions.{key} no longer has {rule}")
            head_pairs = hook_pairs(new)
            for pair in hook_pairs(base):
                if not covered(pair, head_pairs):
                    event, tool, command = pair
                    why.append(f"hooks.{event} no longer runs {command} for {tool}")
            if new.get("disableAllHooks") and not base.get("disableAllHooks"):
                why.append("disableAllHooks turns every hook off")
            mode = default_mode(new)
            if mode != default_mode(base) and mode not in SAFE_MODES:
                why.append(f"permissions.defaultMode {mode} skips permission prompts")
    if not why:
        return None
    return Failure(
        "claude-settings-loosened",
        "settings under .claude/ may be tightened, never loosened (CLAUDE.md):"
        " deny, ask and hooks must stay a superset of main's",
        [SETTINGS],
        "keep main's entries (replace a rule only with a stricter one in the"
        " same change); if the loosening is intended, put it in its own pull"
        f" request and ask a platform owner ({OWNERS_FILE} on main) to add the"
        f" {LABEL} label after your last push",
        why,
        label_can_pass=True,
    )


def is_guardrail(path: str) -> bool:
    return path.startswith(GUARDRAIL_DIRS) or path in GUARDRAIL_FILES


def guardrail_changed(diff: list[Change]) -> Failure | None:
    hits = [c for c in diff if c.existed and is_guardrail(c.path)]
    if not hits:
        return None
    why = []
    for c in hits:
        if c.deleted:
            why.append(f"{c.path} is deleted")
        elif c.old_blob == c.new_blob:
            why.append(f"{c.path} changes mode {c.old_mode} -> {c.new_mode}")
        else:
            why.append(f"{c.path} is changed")
    return Failure(
        "guardrail-file-changed",
        "hooks under .claude/hooks/ and .githooks/, and this check's own files,"
        " are never weakened; whether a change weakens one cannot be read from"
        " its text, so a platform owner approves every change",
        [c.path for c in hits],
        "move the guardrail change into its own pull request and ask a platform"
        f" owner ({OWNERS_FILE} on main) to add the {LABEL} label after your"
        " last push; any push after the label voids it",
        why,
        label_can_pass=True,
    )


def status(text: str) -> str | None:
    m = STATUS_LINE.search(text)
    return m.group(1) if m else None


def without_status(text: str) -> str:
    text = text.replace("\r\n", "\n")
    return STATUS_LINE.sub("- Status:", text, count=1)


def accepted_adr_edited(
    diff: list[Change], merge_base: str, head: str
) -> Failure | None:
    files, why = [], []
    for c in diff:
        if not (c.existed and ADR.match(c.path)):
            continue
        before = show(merge_base, c.path) or ""
        if (status(before) or "").lower() != "accepted":
            continue
        after = None if c.deleted else show(head, c.path)
        if after is None:
            files.append(c.path)
            why.append(f"{c.path} is accepted and is deleted or renamed")
            continue
        new_status = status(after.replace("\r\n", "\n")) or "(none)"
        if without_status(before) != without_status(after):
            files.append(c.path)
            why.append(f"{c.path} is accepted and changes beyond its status line")
        elif not STATUS_AFTER_ACCEPTED.match(new_status):
            files.append(c.path)
            why.append(f"{c.path} goes from Accepted to {new_status}")
    if not files:
        return None
    return Failure(
        "accepted-adr-edited",
        "an accepted ADR is never edited in place (docs/adr/README.md); it is"
        " superseded by a new one",
        files,
        "restore the accepted ADR, write a new ADR with the change, and in this"
        " pull request change only the old ADR's status line to"
        " 'Superseded by NNNN'",
        why,
    )


def spec_refs(base: str, head: str) -> list[str]:
    """Every ``Spec:`` trailer value on the commits main does not have."""
    out = git(
        "log",
        "--format=%(trailers:key=Spec,valueonly,separator=%x0a)",
        f"{base}..{head}",
    )
    return list(dict.fromkeys(v.strip() for v in out.splitlines() if v.strip()))


def spec_problem(ref: str, base: str) -> str:
    """'' when ref names a spec approved on base, else why it does not."""
    folder = ref.rstrip("/")
    if not SPEC_REF.match(folder):
        return f"Spec: {ref} is not specs/<id> (lower case, digits, hyphens)"
    spec = show(base, f"{folder}/spec.md")
    if spec is None:
        return f"{folder}/spec.md is not on main; merge the spec first"
    head_block = spec.split("\n---", 1)[0] if spec.startswith("---") else ""
    status = SPEC_STATUS.search(head_block)
    if not status or status.group(1) != "approved":
        found = status.group(1) if status else "missing"
        return f"{folder}/spec.md on main has status {found}, not approved"
    if show(base, f"{folder}/plan.md") is None:
        return f"{folder}/plan.md is not on main"
    return ""


def spec_not_approved(diff: list[Change], base: str, head: str) -> Failure | None:
    judged = [c.path for c in diff if is_judged(c.path)]
    if not judged:
        return None
    refs = spec_refs(base, head)
    problems = [spec_problem(ref, base) for ref in refs]
    if refs and not all(problems):
        return None
    return Failure(
        "spec-not-approved",
        "code for a change is never merged without an approved spec and plan"
        " for it (specs/README.md); the spec is reviewed before the code",
        judged,
        "merge specs/<id>/spec.md (status: approved) and plan.md to main"
        " first, then add the trailer `Spec: specs/<id>` to a commit on this"
        " branch (git commit --allow-empty --trailer 'Spec: specs/<id>')",
        [p for p in problems if p] or ["no commit carries a Spec: trailer"],
        notice_locally=True,
    )


# --- the approving label -------------------------------------------------------


def owners(base: str) -> set[str]:
    text = show(base, OWNERS_FILE) or ""
    return {
        line.strip().lower()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


def when(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def approval(events: list[dict[str, Any]], pushed_at: str, allowed: set[str]) -> str:
    """'' when the label approves the current head, else why it does not."""
    mine = sorted(
        (
            e
            for e in events
            if e.get("event") in ("labeled", "unlabeled")
            and (e.get("label") or {}).get("name") == LABEL
        ),
        key=lambda e: when(str(e["created_at"])),
    )
    if not mine or mine[-1]["event"] != "labeled":
        return f"the PR has no {LABEL} label"
    last = mine[-1]
    login = str((last.get("actor") or {}).get("login", ""))
    if login.lower() not in allowed:
        return f"{LABEL} was added by {login}, who is not in main's {OWNERS_FILE}"
    if when(str(last["created_at"])) <= when(pushed_at):
        return f"{LABEL} was added before the last push; ask for it again"
    return ""


# --- running --------------------------------------------------------------------


def local_base(head: str) -> str | None:
    """VERIFY_BASE, else the first of origin/main and main that exists."""
    if base := os.environ.get("VERIFY_BASE"):
        return base
    for ref in ("origin/main", "main"):
        try:
            git("merge-base", head, ref)
        except ReadError:
            continue
        return ref
    return None


def report(f: Failure) -> None:
    print(f"pr rules FAILED: {f.rule}")
    print(f"rule:  {f.statement}")
    print(f"files: {', '.join(f.files)}")
    for line in f.why:
        print(f"why:   {line}")
    print(f"split: {f.split}")
    print()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check what a PR changes at once.")
    parser.add_argument("--base", help="main, or the PR's base SHA")
    parser.add_argument("--head", default="HEAD", help="the PR's head")
    parser.add_argument("--label-events", help="JSON list of the PR's label events")
    parser.add_argument("--pushed-at", help="when the head was pushed (ISO 8601)")
    parser.add_argument(
        "--local", action="store_true", help="no labels: report, do not fail"
    )
    args = parser.parse_args(argv)
    if bool(args.label_events) != bool(args.pushed_at):
        parser.error("--label-events and --pushed-at go together")
    if not args.base:
        if not args.local:
            parser.error("--base is required outside --local")
        args.base = local_base(args.head)
        if not args.base:
            print("pr rules skipped: no main to compare with; CI's pr rules job checks")
            return 0

    try:
        for rev in (args.base, args.head):
            git("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
        merge_base = git("merge-base", args.base, args.head).strip()
        diff = changes(merge_base, args.head)
        found = [
            f
            for f in (
                evals_with_judged_code(diff),
                settings_loosened(diff, merge_base, args.head),
                guardrail_changed(diff),
                accepted_adr_edited(diff, merge_base, args.head),
                spec_not_approved(diff, args.base, args.head),
            )
            if f
        ]
        events: list[dict[str, Any]] = []
        if args.label_events:
            with open(args.label_events, encoding="utf-8") as fh:
                events = json.load(fh)
        allowed = owners(args.base)
    except (ReadError, OSError, ValueError) as error:
        print(f"pr rules could not read {args.base}...{args.head}: {error}")
        return 2

    failed = 0
    for f in found:
        if (f.label_can_pass or f.notice_locally) and args.local:
            need = "platform label" if f.label_can_pass else "an approved spec"
            print(f"pr rules NOTICE: {f.rule} needs {need} in CI")
            print(f"files: {', '.join(f.files)}")
            for line in f.why:
                print(f"why:   {line}")
            print()
            continue
        if f.label_can_pass and args.pushed_at:
            missing = approval(events, args.pushed_at, allowed)
            if not missing:
                print(f"pr rules: {f.rule} approved with the {LABEL} label")
                continue
            f.why.append(missing)
        report(f)
        failed += 1
    if failed:
        print(f"pr rules: {failed} rule(s) failed; see split: for each")
        return 1
    print(f"pr rules passed: 5 rule(s), {len(diff)} file(s) since {merge_base[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
