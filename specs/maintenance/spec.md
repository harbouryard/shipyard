---
status: approved
---

# Template maintenance: spec

<!-- Template-only (copier.yml _exclude): projects write and approve their
own. Cite it with the commit trailer `Spec: specs/maintenance`. -->

## Goal and success measure

Keep the template's dependencies, pins and lockfiles current without a new
spec per bump. Success: `make ci` passes on the bump, with no change in
behaviour.

## Autonomy

Dependabot proposes the bump. A maintainer reviews it and adds the `Spec:`
trailer. Nothing merges without that review.

## Tools and risk tiers

None. Maintenance adds or changes no agent tool. A pull request that changes
a ToolSpec, a risk tier or a tool's behaviour is not maintenance and needs
its own spec.

## Approval points

Code-owner review of the pull request. No change to the server approval gate
is maintenance.

## Data touched

None.

## Untrusted input

Upstream package contents. They are covered by the pinned lockfiles, SHA-pinned
Actions and the required checks.

## Failure and recovery

If a bump breaks a check, the pull request does not merge. If a bump breaks
something after merge, revert the merge commit.

## Observability

None beyond CI results.

## Evals

The existing eval suite runs on the bump. No eval changes in the same pull
request.

## Concerns

Covers only dependency versions, lockfiles, pins and formatting-only fixes
they force. A feature, a behaviour change or a security control change is out
of scope.
