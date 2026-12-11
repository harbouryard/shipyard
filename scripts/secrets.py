"""Secret scan: one pinned gitleaks, one config, run by the pre-commit hook and CI.

    python scripts/secrets.py                 # commits since main, then staged changes
                                              # (no main yet: every commit on HEAD)
    python scripts/secrets.py --staged        # staged changes (the pre-commit hook)
    python scripts/secrets.py --range A..B    # every commit in A..B (CI)
    python scripts/secrets.py --all           # the whole history
    python scripts/secrets.py --pre-push R U  # the pre-push hook: refs on stdin
    python scripts/secrets.py --install-hook  # point git at .githooks/ (make setup)

Both layers run the same binary with the same .gitleaks.toml, so they cannot
disagree about what a secret is; they differ only in when they run and whether
they can be skipped (ADR 0008).

The pre-push hook judges what is actually pushed, whatever made the commits
(a commit with --no-verify, plumbing, cherry-pick, rebase): git lists each ref
it is about to send on stdin, and every new commit is scanned. A push that
would update or delete the remote's default branch is refused outright
(review 2026-12-10: B-1, A-18); branch protection refuses it again on GitHub.

The binary is downloaded once into .cache/gitleaks/<version>/ and its archive is
checked against the SHA-256 pinned below on every run. A mismatch, or a platform
without a pinned checksum, fails closed. To upgrade, change GITLEAKS_VERSION and
copy the new lines from that release's gitleaks_<version>_checksums.txt.

Standard library only, so it runs before `make setup` has installed anything.
"""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".gitleaks.toml"
HOOKS_DIR = ".githooks"

GITLEAKS_VERSION = "8.30.1"
# Lines copied verbatim from gitleaks_<version>_checksums.txt, for the platforms
# we support.
CHECKSUMS = """
b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5  gitleaks_8.30.1_darwin_arm64.tar.gz
dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709  gitleaks_8.30.1_darwin_x64.tar.gz
e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080  gitleaks_8.30.1_linux_arm64.tar.gz
551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  gitleaks_8.30.1_linux_x64.tar.gz
b95f5e4f5c425cedca7ee203d9afd29597e692c4924a12ed42f970537c72cc0f  gitleaks_8.30.1_windows_arm64.zip
d29144deff3a68aa93ced33dddf84b7fdc26070add4aa0f4513094c8332afc4e  gitleaks_8.30.1_windows_x64.zip
"""  # noqa: E501
SHA256 = {f: h for h, f in (line.split() for line in CHECKSUMS.splitlines() if line)}
CACHE = ROOT / ".cache" / "gitleaks" / GITLEAKS_VERSION

ON_FINDING = """
secret scan FAILED: gitleaks found what looks like a secret (value redacted above).
  - Remove it from the change and read it from an environment variable by name
    instead (see .env.example; values live in the secret manager).
  - If the commit was ever pushed, treat the secret as leaked and rotate it;
    deleting the commit or branch does not un-leak it.
  - If it is a deliberate synthetic value, do not skip the hook: add a narrow,
    commented allowlist entry to .gitleaks.toml and get it reviewed (ADR 0008).
"""


def asset() -> str:
    system = {"linux": "linux", "darwin": "darwin", "win32": "windows"}.get(
        sys.platform, sys.platform
    )
    machine = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64"}.get(machine, machine)
    ext = "zip" if system == "windows" else "tar.gz"
    return f"{system}_{arch}.{ext}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ensure() -> Path:
    """Return the pinned gitleaks binary, downloading and verifying it if needed."""
    name = asset()
    archive = CACHE / f"gitleaks_{GITLEAKS_VERSION}_{name}"
    want = SHA256.get(archive.name)
    if want is None:
        sys.exit(f"secret scan: no pinned gitleaks build for {name}; add its checksum")
    exe = CACHE / ("gitleaks.exe" if name.endswith(".zip") else "gitleaks")

    if not archive.exists():
        url = (
            "https://github.com/gitleaks/gitleaks/releases/download/"
            f"v{GITLEAKS_VERSION}/{archive.name}"
        )
        print(
            f"secret scan: downloading gitleaks {GITLEAKS_VERSION} ({name})", flush=True
        )
        CACHE.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CACHE)
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(url) as resp:
            shutil.copyfileobj(resp, out)
        Path(tmp).replace(archive)
        exe.unlink(missing_ok=True)

    got = sha256(archive)
    if got != want:
        archive.unlink()
        exe.unlink(missing_ok=True)
        sys.exit(
            f"secret scan: checksum mismatch for {archive.name}\n"
            f"  expected {want}\n  got      {got}\nrefusing to run it"
        )

    if not exe.exists():
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extract(exe.name, CACHE)
        else:
            with tarfile.open(archive) as t:
                t.extract(exe.name, CACHE, filter="data")
        exe.chmod(0o755)
    return exe


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def inside_repo() -> bool:
    try:
        return git("rev-parse", "--is-inside-work-tree") == "true"
    except subprocess.CalledProcessError:
        return False


def has_commits() -> bool:
    try:
        git("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    except subprocess.CalledProcessError:
        return False
    return True


def since_main() -> str | None:
    """The --log-opts range of commits this branch adds to main. None when
    HEAD has no commits yet. With no main to compare with (a new project, a
    branch under another name), every commit on HEAD: never less than main
    would give (review 2026-12-10: E-4)."""
    if not has_commits():
        return None
    for ref in ("origin/main", "main"):
        try:
            return f"{git('merge-base', 'HEAD', ref)}..HEAD"
        except subprocess.CalledProcessError:
            continue
    return "HEAD"


def default_branch(remote: str) -> str:
    """The remote's default branch from refs/remotes/<remote>/HEAD, else main."""
    try:
        ref = git("symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    except subprocess.CalledProcessError:
        return "main"
    return ref.removeprefix(f"{remote}/") or "main"


def is_zero(sha: str) -> bool:
    return set(sha) == {"0"}


def pre_push(remote: str) -> int:
    """Refuse the default branch, then scan the commits each ref adds."""
    refs = [line.split() for line in sys.stdin.read().splitlines() if line.strip()]
    if any(len(ref) != 4 for ref in refs):
        print("secret scan FAILED: unexpected pre-push input from git", file=sys.stderr)
        return 1
    branch = default_branch(remote)
    for _, _, remote_ref, _ in refs:
        if remote_ref == f"refs/heads/{branch}":
            print(
                f"push refused: this push would update or delete {branch} on"
                f" {remote}. Changes reach {branch} only through a reviewed pull"
                " request: push your own branch and open one.",
                file=sys.stderr,
            )
            return 1
    for _, local_sha, remote_ref, remote_sha in refs:
        if is_zero(local_sha):
            continue  # a deletion adds no commits
        if is_zero(remote_sha):
            try:
                base = git("merge-base", local_sha, f"{remote}/{branch}")
            except subprocess.CalledProcessError:
                base = ""
            commits = f"{base}..{local_sha}" if base else local_sha
        else:
            commits = f"{remote_sha}..{local_sha}"
        print(f"secret scan: {remote_ref} ({commits})", flush=True)
        if code := scan([f"--log-opts={commits}"]):
            return code
    return 0


def scan(extra: list[str]) -> int:
    cmd = [
        str(ensure()),
        "git",
        "--config",
        str(CONFIG),
        "--redact",
        "--no-banner",
        "--verbose",
        *extra,
        str(ROOT),
    ]
    code = subprocess.run(cmd, cwd=ROOT).returncode
    if code:
        print(ON_FINDING, file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="staged changes only")
    mode.add_argument("--range", metavar="A..B", help="every commit in a git range")
    mode.add_argument("--all", action="store_true", help="the whole history")
    mode.add_argument(
        "--pre-push",
        nargs=2,
        metavar=("REMOTE", "URL"),
        help="the pre-push hook: refuse the default branch, scan the pushed refs",
    )
    mode.add_argument(
        "--install-hook",
        action="store_true",
        help=f"set core.hooksPath to {HOOKS_DIR} and fetch gitleaks",
    )
    args = parser.parse_args(argv)

    if args.install_hook:
        if not inside_repo():
            # A copy whose `git init` task did not run, or a folder git does not know
            # (review 2026-12-10: E-4). Nothing can be committed here, so
            # nothing goes unscanned; say how to get the hooks.
            print(
                "secret scan: not a git repository, so no git hooks were installed."
                " Run `git init --initial-branch=main`, then `make setup` again.",
                flush=True,
            )
            return 0
        git("config", "core.hooksPath", HOOKS_DIR)
        ensure()
        print(f"secret scan: git hooks installed (core.hooksPath={HOOKS_DIR})")
        return 0
    if args.pre_push:
        return pre_push(args.pre_push[0])
    if args.staged:
        return scan(["--pre-commit", "--staged"])
    if args.range:
        return scan([f"--log-opts={args.range}"])
    if args.all:
        return scan([])
    commits = since_main()
    if commits is None:
        print("secret scan: no commits yet", flush=True)
    else:
        where = "since main" if commits != "HEAD" else "on HEAD (no main yet)"
        print(f"secret scan: commits {where}", flush=True)
        if code := scan([f"--log-opts={commits}"]):
            return code
    print("secret scan: staged changes", flush=True)
    return scan(["--pre-commit", "--staged"])


if __name__ == "__main__":
    sys.exit(main())
