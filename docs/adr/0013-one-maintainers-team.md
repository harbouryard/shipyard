# 0013. One maintainers team, plus docs, until reviewers really differ

- Status: Proposed
- Date: 2026-12-12

## Context

CODEOWNERS named nine teams (`maintainers`, `security`, `tech-leads`,
`backend`, `frontend`, `platform`, `product-owners`, `service-owners`,
`docs-owners`), and each folder README repeated its owner. On 2026-12-12 all
nine teams had the same two members and the same `write` access to this
repository. Nine names for one group of reviewers made ownership look
specialised when it was not.

The one real difference was pending: a third person was invited to
`docs-owners` (and to `maintainers`) on 2026-12-09.

The simplicity review of 2026-12-11 (M3, S2) proposed one team. It also asked
for a fresh check of team membership before the change and for shorter, accurate
guidance.

## Decision

1. CODEOWNERS has a catch-all for `@ORG/maintainers` and one exception:
   `/docs/` (except `/docs/adr/`) is owned by `@ORG/docs-owners`, the docs
   reviewers. Every folder README names the same owner as CODEOWNERS.
2. `/.claude/` and `/.github/platform-owners` keep explicit lines for the same
   team. The logins in `platform-owners` approve hook and settings changes,
   so that file must stay with whoever owns `.claude/`. A test checks that the
   two lines name the same team.
3. The agent's bot account stays outside every team named in CODEOWNERS
   (`docs/agent-identity.md`). Branch review rules and the `platform-approved`
   label are unchanged.
4. Add an owner line only when an area gets reviewers who really differ from
   `maintainers`, and give that team at least two members.

The root `CLAUDE.md` keeps every command and invariant with shorter
healthy-output examples, and examples use forward slashes.

## Strongest rejected alternative

**Keep the nine teams for later growth.** The names would be ready when
specialised reviewers join. Rejected: today they route every review to the same
people under different names, and a team that exists only on paper hides which
areas lack an independent reviewer. Splitting later is one line and one team.

## Consequences

Positive:

- One place to change who reviews code, and owner lines that say who actually
  reviews.
- The docs reviewers can review docs without becoming code owners of
  `.claude/`, security files or ADRs.

Negative:

- Specialised ownership has to be added back when reviewers diverge.
- Unused teams have to be deleted on GitHub after this merges, or they linger
  with write access.
