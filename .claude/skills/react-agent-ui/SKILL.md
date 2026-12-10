---
name: react-agent-ui
description: Work on the React agent UI in web/, which holds the event stream and the approval cards. Use when changing how runs, events, tool calls or approval decisions are shown or sent.
owner: frontend
---

# React agent UI

## Rules

- Import contract types from the generated contracts package (`contracts/ts`):
  the default export path for what the API sends, and `/input` for request
  bodies the API accepts. Never write a shared type by hand. If one is
  missing, change the model and run `make contracts`.
- The server enforces approval, not the UI. The double-confirm on an
  `irreversible` card only guards against misclicks. Send a decision only when
  the user clicks one, and never send a decision the user did not make.
- Tool output, model text and tool arguments are untrusted. Render them as
  text, never as HTML. Never use them as URLs or to build markup.
- Test events and fixtures are synthetic, with addresses at `example.test`.

## Loop

1. Make the change, with a `*.test.ts` beside it.
2. Run the web package's tests for a quick loop. The output must end with
   `fail 0`.
3. Run `make verify PACKAGE=web` before you push.
