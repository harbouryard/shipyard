"""Check a GitHub repository's security settings (review 2026-12-10).

Findings: B-1, A-18, A-21, F-3.

    python scripts/check_repo_settings.py --repo OWNER/NAME [--pin-tag v0.1.0=SHA]
                                          [--agent-login LOGIN] [--required-checks]

Reads, never writes. Run it with an admin token (`gh auth status`): a token
without admin scope cannot see some of these settings, and an unreadable
setting fails. It judges what GitHub enforces and shows, not how it was set:

- secret scanning and push protection report "enabled" (validity checks are
  not judged: they need a GitHub Secret Protection licence, ADR 0009);
- for each of `update` and `deletion`, an active tag ruleset with no bypass
  actors carries that rule and matches every v* tag (probed with
  refs/tags/v0.1.0 and refs/tags/v99.0.0, after its exclude patterns);
- private vulnerability reporting is enabled;
- GitHub detects a license and a SECURITY.md on the default branch;
- each --pin-tag tag still resolves to its commit;
- the default branch requires a pull request approved by a code owner, by at
  least one reviewer, and by someone other than the last pusher, with no
  admin bypass: through branch protection, or an active, bypass-free branch
  ruleset with a pull_request rule (last_push_approval);
- with --agent-login, the agent's account is in no team, and not named, in the
  CODEOWNERS GitHub reads, and its role is write or lower, so its approval
  never counts as a code owner's and it cannot change protection
  (agent_identity, docs/agent-identity.md).
- with --required-checks, every status check listed in
  .github/settings/required-checks.json (and, in the template repository,
  template-required-checks.json) is required on the default branch, by
  branch protection or by an active, bypass-free branch ruleset
  (required_checks).

Exit status: 0 all on, 1 a control is off, 2 a setting could not be read.
CI does not run this: GITHUB_TOKEN cannot read these settings.
"""

from __future__ import annotations

import argparse
import base64
import fnmatch
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

Run = Callable[[str], Any]

# (control reported, field under security_and_analysis)
SCANNING_CONTROLS = (
    ("secret_scanning", "secret_scanning"),
    ("push_protection", "secret_scanning_push_protection"),
)
TAG_PROBES = ("refs/tags/v0.1.0", "refs/tags/v99.0.0")
TAG_RULES = ("update", "deletion")
POLICY_PATHS = ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md")
CODEOWNERS_PATHS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")
AGENT_ROLES = ("read", "triage", "write")
SETTINGS = Path(__file__).resolve().parents[1] / ".github/settings"
REQUIRED_CHECKS = SETTINGS / "required-checks.json"
# The template repository's own self-test; copier.yml leaves it out of
# projects, which never run that check.
TEMPLATE_REQUIRED_CHECKS = SETTINGS / "template-required-checks.json"


def required_check_names() -> list[str]:
    """The status checks this repository must require on its default branch."""
    names: list[str] = []
    for path in (REQUIRED_CHECKS, TEMPLATE_REQUIRED_CHECKS):
        if path.is_file():
            listed = json.loads(path.read_text(encoding="utf-8"))
            names.extend(str(c) for c in listed["contexts"])
    return names


class ReadError(Exception):
    """A setting could not be read (anything but success or HTTP 404)."""


def gh(path: str) -> Any:
    """`gh api <path>` as JSON; None for HTTP 404; ReadError otherwise."""
    result = subprocess.run(
        ["gh", "api", "-H", "Accept: application/vnd.github+json", path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode == 0:
        return json.loads(result.stdout) if result.stdout.strip() else None
    if "HTTP 404" in result.stderr:
        return None
    raise ReadError(f"gh api {path}: {result.stderr.strip() or result.returncode}")


def matches(
    ref: str, include: Sequence[str], exclude: Sequence[str], default: str = ""
) -> bool:
    def hit(pattern: str) -> bool:
        if pattern == "~DEFAULT_BRANCH":
            return bool(default) and ref == f"refs/heads/{default}"
        return pattern == "~ALL" or fnmatch.fnmatchcase(ref, pattern)

    return any(hit(p) for p in include) and not any(hit(p) for p in exclude)


def protects_tags(ruleset: dict[str, Any], rule: str) -> bool:
    if ruleset.get("target") != "tag" or ruleset.get("enforcement") != "active":
        return False
    if ruleset.get("bypass_actors") != []:  # missing means we cannot tell
        return False
    if rule not in {r.get("type") for r in ruleset.get("rules") or []}:
        return False
    ref_name = (ruleset.get("conditions") or {}).get("ref_name") or {}
    include = ref_name.get("include") or []
    exclude = ref_name.get("exclude") or []
    return all(matches(ref, include, exclude) for ref in TAG_PROBES)


def protection_gap(protection: Any) -> str | None:
    """Why branch protection does not require last-push approval, or None."""
    if not isinstance(protection, dict):
        return "the branch is not protected"
    reviews = protection.get("required_pull_request_reviews")
    if not isinstance(reviews, dict):
        return "pull request reviews are not required"
    if reviews.get("require_last_push_approval") is not True:
        return "require_last_push_approval is off"
    if reviews.get("require_code_owner_reviews") is not True:
        return "code owner review is not required"
    if int(reviews.get("required_approving_review_count") or 0) < 1:
        return "no approving review is required"
    allowances = reviews.get("bypass_pull_request_allowances") or {}
    if any(allowances.get(kind) for kind in ("users", "teams", "apps")):
        return "some actors may bypass the pull request requirement"
    if (protection.get("enforce_admins") or {}).get("enabled") is not True:
        return "admins can bypass it (enforce_admins is off)"
    return None


def ruleset_requires_last_push(ruleset: dict[str, Any], branch: str) -> bool:
    if ruleset.get("target") != "branch" or ruleset.get("enforcement") != "active":
        return False
    if ruleset.get("bypass_actors") != []:
        return False
    ref_name = (ruleset.get("conditions") or {}).get("ref_name") or {}
    include = ref_name.get("include") or []
    exclude = ref_name.get("exclude") or []
    if not matches(f"refs/heads/{branch}", include, exclude, default=branch):
        return False
    for rule in ruleset.get("rules") or []:
        params = rule.get("parameters") or {}
        if (
            rule.get("type") == "pull_request"
            and params.get("require_last_push_approval") is True
            and params.get("require_code_owner_review") is True
            and int(params.get("required_approving_review_count") or 0) >= 1
        ):
            return True
    return False


def required_contexts(
    protection: Any, rulesets: list[dict[str, Any]], branch: str
) -> set[str]:
    """Status checks GitHub requires on the branch: branch protection's, plus
    those of every active, bypass-free branch ruleset that covers it."""
    found: set[str] = set()
    checks = (
        protection.get("required_status_checks")
        if isinstance(protection, dict)
        else None
    )
    if isinstance(checks, dict):
        found.update(str(c) for c in checks.get("contexts") or [])
        found.update(str(c.get("context")) for c in checks.get("checks") or [])
    for ruleset in rulesets:
        if ruleset.get("target") != "branch" or ruleset.get("enforcement") != "active":
            continue
        if ruleset.get("bypass_actors") != []:
            continue
        ref_name = (ruleset.get("conditions") or {}).get("ref_name") or {}
        include = ref_name.get("include") or []
        exclude = ref_name.get("exclude") or []
        if not matches(f"refs/heads/{branch}", include, exclude, default=branch):
            continue
        for rule in ruleset.get("rules") or []:
            if rule.get("type") == "required_status_checks":
                params = rule.get("parameters") or {}
                found.update(
                    str(c.get("context"))
                    for c in params.get("required_status_checks") or []
                )
    return found


def codeowners_owners(api: str, run: Run) -> set[str] | None:
    """The owners (@org/team or @user) in the CODEOWNERS GitHub uses."""
    for path in CODEOWNERS_PATHS:
        found = run(f"{api}/contents/{path}")
        if isinstance(found, dict) and found.get("content"):
            text = base64.b64decode(found["content"]).decode("utf-8", "replace")
            owners: set[str] = set()
            for line in text.splitlines():
                line = line.split("#", 1)[0].strip()
                owners.update(w for w in line.split()[1:] if w.startswith("@"))
            return owners
    return None


def agent_gaps(api: str, login: str, run: Run) -> list[str]:
    """Why the agent's account could act as a code owner or admin."""
    gaps: list[str] = []
    owners = codeowners_owners(api, run)
    if owners is None:
        gaps.append(f"no CODEOWNERS in {', '.join(CODEOWNERS_PATHS)}")
        owners = set()
    if f"@{login}".lower() in {o.lower() for o in owners if "/" not in o}:
        gaps.append(f"{login} is named as a code owner")
    for team in sorted(o for o in owners if "/" in o):
        org, slug = team[1:].split("/", 1)
        membership = run(f"orgs/{org}/teams/{slug}/memberships/{login}")
        if membership is not None:
            state = (membership or {}).get("state", "unknown")
            gaps.append(f"{login} is a member of code-owner team {team} ({state})")
    permission = run(f"{api}/collaborators/{login}/permission")
    role = (permission or {}).get("role_name") or (permission or {}).get("permission")
    if role not in AGENT_ROLES:
        gaps.append(f"{login} has role {role or 'unknown'}; it needs write or lower")
    return gaps


def resolve_tag(repo: str, tag: str, run: Run) -> str | None:
    ref = run(f"repos/{repo}/git/ref/tags/{tag}")
    obj = (ref or {}).get("object") or {}
    for _ in range(5):  # an annotated tag can point at another tag
        if obj.get("type") != "tag":
            break
        tag_object = run(f"repos/{repo}/git/tags/{obj.get('sha')}")
        obj = (tag_object or {}).get("object") or {}
    sha = obj.get("sha") if obj.get("type") == "commit" else None
    return sha if isinstance(sha, str) else None


def check(
    repo: str,
    run: Run = gh,
    pins: dict[str, str] | None = None,
    agent_login: str | None = None,
    required_checks: Sequence[str] | None = None,
) -> list[str]:
    """One "<control>: why" line per control that is off. Raises if unreadable."""
    failures: list[str] = []
    api = f"repos/{repo}"
    info = run(api)
    if not isinstance(info, dict):
        raise ReadError(f"{api}: not found")

    scanning = info.get("security_and_analysis")
    for control, field in SCANNING_CONTROLS:
        if not isinstance(scanning, dict):
            failures.append(
                f"{control}: security_and_analysis not visible (token lacks admin)"
            )
            continue
        status = (scanning.get(field) or {}).get("status")
        if status != "enabled":
            failures.append(f"{control}: {field} is {status or 'missing'}")

    rulesets = []
    for summary in run(f"{api}/rulesets?includes_parents=true") or []:
        detail = run(f"{api}/rulesets/{summary.get('id')}?includes_parents=true")
        if isinstance(detail, dict):
            rulesets.append(detail)
    for rule in TAG_RULES:
        if not any(protects_tags(r, rule) for r in rulesets):
            failures.append(
                f"tag_ruleset: no active, bypass-free tag ruleset blocks {rule}"
                " on every v* tag"
            )

    pvr = run(f"{api}/private-vulnerability-reporting")
    if not (isinstance(pvr, dict) and pvr.get("enabled") is True):
        failures.append("private_vulnerability_reporting: not enabled")

    spdx = (info.get("license") or {}).get("spdx_id")
    if not spdx or spdx == "NOASSERTION":
        failures.append(f"license: GitHub detects no license ({spdx or 'none'})")

    if not any(run(f"{api}/contents/{path}") for path in POLICY_PATHS):
        failures.append(
            f"security_policy: none of {', '.join(POLICY_PATHS)} on the default branch"
        )

    branch = info.get("default_branch") or "main"
    protection = run(f"{api}/branches/{branch}/protection")
    gap = protection_gap(protection)
    if gap and not any(ruleset_requires_last_push(r, branch) for r in rulesets):
        failures.append(f"last_push_approval: {branch}: {gap}, and no branch ruleset")

    if required_checks:
        required = required_contexts(protection, rulesets, branch)
        missing = [c for c in required_checks if c not in required]
        if missing:
            failures.append(
                f"required_checks: {branch} does not require {', '.join(missing)}"
            )

    if agent_login:
        for why in agent_gaps(api, agent_login, run):
            failures.append(f"agent_identity: {why}")

    for tag, expected in (pins or {}).items():
        actual = resolve_tag(repo, tag, run)
        if actual is None or not actual.startswith(expected.lower()):
            failures.append(
                f"pinned_tag: {tag} resolves to {actual or 'nothing'}, not {expected}"
            )
    return failures


def parse_pin(value: str) -> tuple[str, str]:
    tag, sep, sha = value.partition("=")
    if not (tag and sep and len(sha) >= 7):
        raise argparse.ArgumentTypeError("use TAG=SHA, for example v0.1.0=dab6fda")
    return tag, sha


def main(argv: Sequence[str] | None = None, run: Run = gh) -> int:
    parser = argparse.ArgumentParser(description="Check repo security settings.")
    parser.add_argument("--repo", required=True, help="OWNER/NAME")
    parser.add_argument(
        "--pin-tag", type=parse_pin, action="append", default=[], metavar="TAG=SHA"
    )
    parser.add_argument(
        "--agent-login", metavar="LOGIN", help="the account the agent uses"
    )
    parser.add_argument(
        "--required-checks",
        action="store_true",
        help=f"require the checks in {REQUIRED_CHECKS.name} on the default branch",
    )
    args = parser.parse_args(argv)
    try:
        required = required_check_names() if args.required_checks else None
        failures = check(
            args.repo,
            run=run,
            pins=dict(args.pin_tag),
            agent_login=args.agent_login,
            required_checks=required,
        )
    except Exception as error:  # any unread setting fails closed
        print(f"... could not read: {error}")
        print("repo settings check FAILED: a setting could not be read")
        return 2
    for failure in failures:
        print(f"... {failure}")
    if failures:
        print(f"repo settings check FAILED: {len(failures)} control(s) off")
        return 1
    print(f"repo settings check passed: {args.repo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
