"""Check a GitHub repository's security settings (review 2026-12-10: B-1, A-21, F-3).

    python scripts/check_repo_settings.py --repo OWNER/NAME [--pin-tag v0.1.0=SHA]

Reads, never writes. Run it with an admin token (`gh auth status`): a token
without admin scope cannot see some of these settings, and an unreadable
setting fails. It judges what GitHub enforces and shows, not how it was set:

- secret scanning, push protection and validity checks report "enabled";
- for each of `update` and `deletion`, an active tag ruleset with no bypass
  actors carries that rule and matches every v* tag (probed with
  refs/tags/v0.1.0 and refs/tags/v99.0.0, after its exclude patterns);
- private vulnerability reporting is enabled;
- GitHub detects a license and a SECURITY.md on the default branch;
- each --pin-tag tag still resolves to its commit.

Exit status: 0 all on, 1 a control is off, 2 a setting could not be read.
CI does not run this: GITHUB_TOKEN cannot read these settings.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from typing import Any

Run = Callable[[str], Any]

# (control reported, field under security_and_analysis)
SCANNING_CONTROLS = (
    ("secret_scanning", "secret_scanning"),
    ("push_protection", "secret_scanning_push_protection"),
    ("validity_checks", "secret_scanning_validity_checks"),
)
TAG_PROBES = ("refs/tags/v0.1.0", "refs/tags/v99.0.0")
TAG_RULES = ("update", "deletion")
POLICY_PATHS = ("SECURITY.md", ".github/SECURITY.md", "docs/SECURITY.md")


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


def matches(ref: str, include: Sequence[str], exclude: Sequence[str]) -> bool:
    def hit(pattern: str) -> bool:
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


def check(repo: str, run: Run = gh, pins: dict[str, str] | None = None) -> list[str]:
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
    args = parser.parse_args(argv)
    try:
        failures = check(args.repo, run=run, pins=dict(args.pin_tag))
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
