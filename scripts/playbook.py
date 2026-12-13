"""Deterministic steps of the playbook loop (ADR 0016). Standard library only.

    python scripts/playbook.py intents  --before REV --after REV
    python scripts/playbook.py approved --before REV --after REV
    python scripts/playbook.py check-paths --base REV [--only PREFIX]
    python scripts/playbook.py ready spec|build --id ID
    python scripts/playbook.py patch --base REV --out FILE
    python -I scripts/playbook.py apply --patch FILE

ready: whether a dispatched step may run for ID on this checkout of main.
spec needs intent/ID.md and no specs/ID/spec.md; build needs specs/ID/spec.md
with status: approved and a plan.md. The id is a workflow_dispatch input, so
it is checked against the id pattern before anything uses it.

intents: the intent files (`intent/<id>.md`) that a push to main added or
changed, and that have no `specs/<id>/` folder yet. Prints a JSON list of ids,
for the spec workflow's matrix.

approved: the spec folders whose `spec.md` says `status: approved` at --after
but did not at --before, and which have a plan.md. Prints a JSON list of ids,
for the build workflow's matrix.

check-paths: every path the working tree changes against --base, including
untracked files. Fails when an agent changed a path it must never touch
(FORBIDDEN, any CLAUDE.md), or, with --only, anything outside PREFIX. Prints
the changed paths, one per line, when it passes.

patch: stage every change in the working tree, untracked files included
(.gitignore applies), and write it as a binary diff against --base. Fails
when there is no change. The agent's job runs this; the patch is data for
the next jobs (ADR 0017).

apply: apply a patch to the index and working tree of this checkout. git
refuses paths outside the tree and writes through symlinks. The publishing
job runs a copy of this script taken from main before the patch is applied,
with `python -I`, and then check-paths: it never runs code from the patch.

An --before of all zeros, or one that is not in the repository (the first
push), compares with the parent of --after.

Exit status: 0 pass, 1 a check failed, 2 the repository could not be read.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
INTENT = re.compile(r"^intent/([^/]+)\.md$")
SPEC = re.compile(r"^specs/([^/]+)/spec\.md$")
STATUS = re.compile(r"^status:[ \t]*(\S*)[ \t]*$", re.M)
SKIP = ("README", "TEMPLATE")
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# Guardrails, instructions to agents, the check's own scripts and anything
# already approved. An agent's run that changes one is rejected.
FORBIDDEN = (
    ".claude/",
    ".github/",
    ".githooks/",
    "docs/adr/",
    "intent/",
    "specs/",
    "lessons/",
    "scripts/pr_rules.py",
    "scripts/doc_lint.py",
    "scripts/playbook.py",
    ".gitleaks.toml",
    "copier.yml",
    "REVIEW.md",
)


class ReadError(Exception):
    pass


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise ReadError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def show(rev: str, path: str) -> str | None:
    done = subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return done.stdout if done.returncode == 0 else None


def exists(rev: str, path: str) -> bool:
    done = subprocess.run(
        ["git", "cat-file", "-e", f"{rev}:{path}"], capture_output=True
    )
    return done.returncode == 0


def before_rev(before: str, after: str) -> str:
    if before and set(before) != {"0"}:
        done = subprocess.run(
            ["git", "cat-file", "-e", f"{before}^{{commit}}"], capture_output=True
        )
        if done.returncode == 0:
            return before
    parent = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{after}^"],
        capture_output=True,
        text=True,
    )
    if parent.returncode == 0:
        return parent.stdout.strip()
    return EMPTY_TREE  # a root commit: everything in it is new


def changed(before: str, after: str) -> list[str]:
    out = git(
        "diff", "--name-only", "--no-renames", "--diff-filter=AM", "-z", before, after
    )
    return [p for p in out.split("\0") if p]


def status(text: str | None) -> str:
    if not text or not text.startswith("---"):
        return ""
    match = STATUS.search(text.split("\n---", 1)[0])
    return match.group(1) if match else ""


def intents(before: str, after: str) -> list[str]:
    ids = []
    for path in changed(before_rev(before, after), after):
        match = INTENT.match(path)
        if not match or match.group(1) in SKIP or not ID.match(match.group(1)):
            continue
        if exists(after, f"specs/{match.group(1)}/spec.md"):
            continue  # already has a spec: an edit to the intent is not a new one
        ids.append(match.group(1))
    return ids


def approved(before: str, after: str) -> list[str]:
    base = before_rev(before, after)
    ids = []
    for path in changed(base, after):
        match = SPEC.match(path)
        if not match or not ID.match(match.group(1)):
            continue
        folder = f"specs/{match.group(1)}"
        if status(show(after, path)) != "approved":
            continue
        if status(show(base, path)) == "approved":
            continue  # was approved already: an edit is not a new approval
        if not exists(after, f"{folder}/plan.md"):
            continue
        ids.append(match.group(1))
    return ids


def working_changes(base: str) -> list[str]:
    tracked = git("diff", "--name-only", "--no-renames", "-z", base)
    untracked = git("ls-files", "--others", "--exclude-standard", "-z")
    paths = {p for p in (tracked + untracked).split("\0") if p}
    return sorted(paths)


def forbidden(path: str, only: str | None) -> str:
    low = path.lower()
    if only:
        return "" if path.startswith(only) else f"outside {only}"
    if low.endswith("claude.md"):
        return "agent instructions (CLAUDE.md)"
    for prefix in FORBIDDEN:
        if low.startswith(prefix.lower()):
            return f"under {prefix}" if prefix.endswith("/") else "guarded file"
    return ""


def check_paths(base: str, only: str | None) -> int:
    paths = working_changes(base)
    bad = [(p, why) for p in paths if (why := forbidden(p, only))]
    for path, why in bad:
        print(f"playbook FAILED: {path}: an agent may not change this ({why})")
    if bad:
        return 1
    for path in paths:
        print(path)
    return 0


def make_patch(base: str, out: Path) -> int:
    git("add", "-A")
    done = subprocess.run(
        ["git", "diff", "--cached", "--binary", "--no-renames", base],
        capture_output=True,
    )
    if done.returncode != 0:
        raise ReadError(f"git diff {base}: {done.stderr.decode(errors='replace')}")
    if not done.stdout:
        print("playbook FAILED: the agent changed nothing")
        return 1
    out.write_bytes(done.stdout)
    names = git("diff", "--cached", "--name-only", "--no-renames", "-z", base)
    for path in sorted(p for p in names.split("\0") if p):
        print(path)
    return 0


def apply_patch(patch: Path) -> int:
    done = subprocess.run(
        ["git", "apply", "--index", "--whitespace=nowarn", str(patch)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode != 0:
        print(f"playbook FAILED: the patch does not apply: {done.stderr.strip()}")
        return 1
    print(f"playbook: applied {patch.name}")
    return 0


def ready(step: str, ident: str) -> int:
    """Whether a dispatched step may run for ident, read from the checkout of
    main. The id comes from a workflow_dispatch input: untrusted until here."""

    def fail(why: str) -> int:
        print(f"playbook FAILED: {step} {ident!r}: {why}")
        return 1

    if not ID.match(ident):
        return fail("an id is lower case letters, digits and hyphens")
    spec_md = Path("specs") / ident / "spec.md"
    if step == "spec":
        if not (Path("intent") / f"{ident}.md").is_file():
            return fail(f"intent/{ident}.md is not on main")
        if spec_md.is_file():
            return fail(f"specs/{ident}/spec.md exists already")
    else:
        if status(spec_md.read_text("utf-8") if spec_md.is_file() else None) != (
            "approved"
        ):
            return fail(f"specs/{ident}/spec.md is not approved on main")
        if not (Path("specs") / ident / "plan.md").is_file():
            return fail(f"specs/{ident}/plan.md is not on main")
    print(f"playbook: {step} {ident} may run")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Playbook loop helpers.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("intents", "approved"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--before", default="")
        cmd.add_argument("--after", default="HEAD")
    paths = sub.add_parser("check-paths")
    paths.add_argument("--base", default="HEAD")
    paths.add_argument("--only", help="every change must be under this prefix")
    mk = sub.add_parser("patch")
    mk.add_argument("--base", required=True)
    mk.add_argument("--out", required=True, type=Path)
    ap = sub.add_parser("apply")
    ap.add_argument("--patch", required=True, type=Path)
    can = sub.add_parser("ready")
    can.add_argument("step", choices=("spec", "build"))
    can.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "ready":
            return ready(args.step, args.id)
        if args.command == "patch":
            return make_patch(args.base, args.out)
        if args.command == "apply":
            return apply_patch(args.patch)
        if args.command == "check-paths":
            return check_paths(args.base, args.only)
        found = (intents if args.command == "intents" else approved)(
            args.before, args.after
        )
    except ReadError as error:
        print(f"playbook could not read the repository: {error}", file=sys.stderr)
        return 2
    print(json.dumps(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
