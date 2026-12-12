---
autonomy: act-with-approval
side_effects: agents open branches, pull requests and comments in this repository through the bot account; nothing outside the repository
data_touched: repository files only (intent/, specs/, code, tests, evals); invented records only
success_measure: from one merged intent, the loop opens a spec PR, then after the spec merges a code PR (and a separate evals PR) that passes make ci, with a human approving only by merging
---

# Intent: automate the SDLC loop from intent to merged change

Engineers who copy the template should spend their time on the intent and on
approvals, not on writing every spec, plan, code change and review by hand.
Today the template checks each step but runs none of them. Give it skills
that do each step, and workflows that run the next step when a human merges
the previous one.
