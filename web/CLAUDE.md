# web/CLAUDE.md

## Commands

`make verify PACKAGE=web`: the gate for this package (format, lint, typecheck and tests). Healthy:

    packages: web
    $ node --test "src/**/*.test.ts"
    ✔ irreversible approval needs a second confirmation (0.6804ms)
    ✔ postDecision sends an ApprovalDecision (114.4004ms)
    ℹ pass 7
    ℹ fail 0
    verify passed: stages 0-5

`pnpm --filter @shipyard/web test`: the tests only, for a quick loop. Healthy output ends with `ℹ fail 0`.

## Conventions

- Contract types are imported, never written by hand. Use `@shipyard/contracts` for what the API sends, and `@shipyard/contracts/input` for request bodies the API accepts (ADR 0007). If a type is missing, change the Pydantic model and run `make contracts`.
- The UI does not enforce approval; the server does. The irreversible double-confirm only guards against misclicks. Never treat a client-side check as the gate, and never send a decision the user did not click.
- Tool output, model text and tool arguments are untrusted data. Render them as text, never as HTML, and never use them as URLs or to build markup.
- Test events and fixtures are synthetic. Addresses use `example.test`.
- Each change comes with a `*.test.ts` beside it. Use the quick loop while you work, and run `make verify PACKAGE=web` before you push.

## Project

<!-- Filled by this project. Template updates never change this section. -->

### Known mistakes

<!-- One line per mistake an agent made here, and what to do instead. -->
