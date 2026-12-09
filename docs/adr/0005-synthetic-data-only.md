# 0005. Only synthetic data in development and CI

- Status: Proposed
- Date: 2026-12-09

## Context

Development environments, test fixtures, seed scripts, demos and CI logs are
copied, shared and retained far more loosely than production systems. In
agentic projects the risk is higher, because development traffic is routinely
sent to third-party model providers, kept in their logs, written into prompt
traces and saved as recorded responses for tests.

Any real personal, customer or confidential data placed in these environments
inherits all of that exposure.

## Decision

Development and CI use **only synthetic data**: data that is generated or
written by hand and never derived from real records.

This covers:

- database seeds and test fixtures;
- prompts, conversation histories and documents used in development;
- recorded model responses used by tests;
- evaluation datasets run in CI;
- demo and screenshot data.

Production data, and "anonymised" or "masked" extracts of production data, are
not allowed in development or CI. Synthetic data factories should be derived
from the Pydantic schemas (ADR 0004), so they stay valid as the contracts
change.

## Strongest rejected alternative

**Masked or anonymised production snapshots.**

These give realistic distributions and expose real edge cases early. They were
rejected because:

- Re-identification risk is real, particularly in free text, which is exactly
  what agentic systems handle and send to model providers.
- Each environment that holds derived production data takes on legal and
  compliance obligations that development environments are not built to meet.
- Once data reaches a model provider's logs or a shared trace store, it cannot
  reliably be withdrawn.

## Consequences

Positive:

- Fixtures, traces and recorded responses contain no real personal or
  customer records, which removes the largest risk in sharing them.
- Development traffic sent to model providers does not expose real personal or
  customer records.
- Data factories built on the schemas stay in step with contract changes.

Negative:

- Synthetic data misses some edge cases that only real data reveals. Those are
  found later, in an environment the template does not provide.
- Realistic synthetic data, especially natural-language text for agents, takes
  effort to build and maintain.
- Synthetic data does not make an artefact safe to share. A trace built from
  fictional records can still contain an API key, a credential or a
  confidential prompt, so secret scanning and normal review still apply to
  fixtures, traces and recorded responses.

Follow-ups:

- Provide schema-driven data factories and a seed command when the template is
  scaffolded.

## Applicability

The rule for development and CI holds for every project.

Some projects need evaluation against real distributions, for example agent
quality measured on real user traffic. That need is real, but it belongs in a
separate, governed environment with its own access controls, defined by a
project ADR. Such an exception never extends to development or CI, and never
weakens this ADR.
