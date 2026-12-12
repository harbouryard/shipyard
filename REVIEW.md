# Reviewing a pull request

One checklist for people and agents. Read the pull request's spec
(`Spec: specs/<id>` trailer) first. Then make four passes, and report findings
with the two severities below.

## Passes

1. **Bugs.** Does the code do what it claims on every path: errors, retries,
   restarts, empty and large inputs? Do the tests prove it, or only run it?
2. **Security.** Every new tool has a risk tier, and `write` and
   `irreversible` calls go through the server approval gate. No secret, no
   real customer data, and no new network path outside `tools/`. Actions are
   pinned to a commit SHA. No hook or deny rule is loosened.
3. **Spec compliance.** The change matches its approved spec and plan: same
   tools and tiers, same approval points and data, nothing out of scope. A
   change the spec does not cover needs a spec change merged first.
4. **Agent safety.** Text from tools, documents and users stays data and never
   becomes instructions. Spans carry no prompt, document or argument content.
   An irreversible effect cannot repeat after a retry or restart. Evals do not
   change in the same pull request as the code they judge.

## Severities

- **Blocking:** a bug, a security or agent-safety gap, or a departure from the
  spec. The pull request does not merge until it is fixed or the spec changes.
- **Nit:** style, naming or wording. Report at most five, and never block on
  them.

## Skip

- `contracts/generated/`: check the model change and `make contracts` drift
  instead.
- Lockfiles, beyond checking that the manifest change explains them.
- Anything a required check already judges (format, lint, types, pins,
  secrets, `pr rules`). Read the check's result, not the diff.
