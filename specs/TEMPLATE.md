---
# Copy to specs/<id>/spec.md, next to a plan.md from specs/PLAN_TEMPLATE.md.
# status: draft | approved. Set approved in the pull request a maintainer
# reviews; code that cites this spec merges only once it is approved on main.
status: draft
---

# <title>: spec

<!-- Every section below is required and must not be empty: `make verify`
runs scripts/doc_lint.py. Write "None" and a reason when a decision does
not apply. Extra sections are allowed. Intent: intent/<id>.md. -->

## Goal and success measure

<!-- What changes for whom, and the one observable result that proves it. -->

## Autonomy

<!-- What the agent may do on its own, and what it may only suggest. -->

## Tools and risk tiers

<!-- Each tool the change adds or uses, with its tier: read, write or
irreversible. If unsure, the higher tier. -->

## Approval points

<!-- Where a human approves, and where the server enforces it. A client,
prompt or model output can never grant approval. -->

## Data touched

<!-- What it reads and writes. Invented records and example.test only. -->

## Untrusted input

<!-- Which tool, document or user text reaches the model, and how it stays
data, never instructions. -->

## Failure and recovery

<!-- What happens on a timeout, a rejected approval, a crash or a retry; how
repeats of irreversible effects are prevented. -->

## Observability

<!-- Spans, events and logs. No prompt, document or argument content. -->

## Evals

<!-- The eval cases that judge this change. They land in their own PR. -->

## Concerns

<!-- Open risks, alternatives rejected, and what is out of scope. -->
