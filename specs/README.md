# specs/

- **Owner:** @harbouryard/maintainers
- **Purpose:** One folder per change, `specs/<id>/`, holding `spec.md` (from `TEMPLATE.md`) and `plan.md` (from `PLAN_TEMPLATE.md`). `make verify` runs `scripts/doc_lint.py`, which fails on a missing or empty section. `specs/reference/` is a filled-in example.
- **Must never happen:** Code for a change is merged without an approved spec and plan for it.
