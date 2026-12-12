# intent/

- **Owner:** @harbouryard/maintainers
- **Purpose:** One intent file per piece of work: copy `TEMPLATE.md` to `intent/<id>.md` and fill in every key. `make verify` runs `scripts/doc_lint.py`, which fails on a missing or empty key.
- **Must never happen:** An intent file that fails the intent lint is merged.
