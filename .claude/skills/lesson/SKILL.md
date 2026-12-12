---
name: lesson
description: Write a lesson in lessons/ from lessons/TEMPLATE.md after an incident, a failed release or a mistake that cost real time, and name its regression check. Use for "/lesson", "write up what went wrong", "post-mortem". Not for routine bug fixes with nothing to learn, and never with real customer data or secrets.
metadata:
  owner: maintainers
---

# Lesson

A lesson is short, so that an agent working in the same area reads it and
does not repeat the mistake.

## Steps

1. Gather what happened from the conversation, the PRs, the CI logs and
   `git log`. Redact secrets and anything about real customers: describe them
   with invented details (ADR 0005).
2. Copy `lessons/TEMPLATE.md` to `lessons/<yyyy-mm-dd>-<slug>.md`, with
   today's date and the area it applies to. Fill in each section in a few
   sentences: what happened, the root cause (not the symptom), the fix (PR
   or commit), the regression check, and "For next time".
3. The regression check is an eval case or a test that fails if the
   problem comes back. If none exists, say so, and propose one as a
   separate change: an eval case lands in its own pull request, apart from
   the fix.
4. Open a pull request with only the lesson.
