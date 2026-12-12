# 0010. One always-running verify job in CI

- Status: Proposed
- Date: 2026-12-12

## Context

CI verified each package in its own job. A `changes` job read
`.github/path-filters.json`, generated from the package graph in
`scripts/verify.py` (`make filters`) and checked for drift in preflight, and
skipped the jobs a pull request could not affect. A final `verify` job combined
the results, because a skipped job counts as passed and the required check
needed one stable name. ADR 0001 asked for path filtering of this kind.

That is eight jobs, a third-party action, a generated file, a Make target and
two CLI flags. The review of 2026-12-11 (simplicity review, M1 and S1) found
that this machinery saved little: the five package steps took 216 s in total,
and every package job also re-ran the repo-wide tests in `scripts/tests`, the
slowest part of verify.

## Decision

1. **CI runs one `verify` job**, on every pull request and push, with no
   dependencies: `make ci CHECK=verify`, all packages. The required check
   name `verify` does not change. A failed or cancelled step fails the check
   directly; there is no skipped job to count as a pass.
2. **Delete the filtering**: `.github/path-filters.json`, the
   `dorny/paths-filter` action and its `pull-requests: read` permission,
   `make filters`, and `--write-filters` / `--check-filters` in
   `scripts/verify.py`.
3. **Keep local scoping.** `make verify-fast` still walks the package graph,
   and `make verify PACKAGE=<pkg>` still checks one package. Such a run of
   some packages skips `scripts/tests` when every changed file since the base
   is inside a package. Any change outside the packages (hooks, settings,
   workflows, scripts, docs), or a missing base, runs them. CI always runs
   them.

`evals`, `secret scan`, `pr rules` and `template self-test` are unchanged.
Action pins, credentials and timeouts are unchanged. This supersedes the
path-filtering consequence in ADR 0001.

## Strongest rejected alternative

**Keep the package jobs but drop the filter**, running all five in parallel
under the combining job. It keeps wall-clock time lower, but it keeps the
combining job and its skip semantics, and still runs `scripts/tests` five
times. Reintroduce parallelism only if measured: when the 95th percentile of
the `verify` job exceeds three minutes over ten pull requests, split out only
the parallelism that the measurement shows is needed.

## Consequences

Positive:

- One CI job, one place to read a verify failure, no generated file to keep in
  sync, one fewer third-party action.
- `scripts/tests` runs once per CI run, not once per package.
- A single-package local loop is faster when only package files changed.

Negative:

- A pull request that changes only one package waits for every package.
- A local `PACKAGE=` run that skips `scripts/tests` can miss a repo-wide
  finding (for example the data policy over a package fixture); CI reports it.
