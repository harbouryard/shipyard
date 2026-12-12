# Template maintenance: plan

## Files

Manifests (`pyproject.toml`, `package.json` files), `uv.lock`,
`pnpm-lock.yaml`, `.github/workflows/*` pins and `.github/dependabot.yml`.

## Order

One pull request per bump, or one per Dependabot group. A reviewer adds
`git commit --allow-empty --trailer 'Spec: specs/maintenance'`.

## Risks

- A breaking upstream change. Contained by the required checks.
- Scope creep: a behaviour change cites this spec. The reviewer rejects it and
  asks for its own spec.

## Proof

`make ci` passes, ending `pr rules passed: 5 rule(s), ...`.
