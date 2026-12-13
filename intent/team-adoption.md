---
autonomy: act-with-approval
side_effects: workflows push branches, open pull requests and post comments in the project's own repository through the bot account; the readiness check reads repository settings and makes one minimal model API call from the project's own Actions; nothing else outside the repository
data_touched: repository files and repository settings only; no secret value is printed or stored; invented records only
success_measure: an engineer who did not build the template copies it, runs make doctor until it reports CI ready and automation enabled, and gets one intent to a merged build within 30 minutes of setup, while a deliberately hostile generated test cannot read the bot's publishing token
---

# Intent: make the template safe and ready for a team's first intent

The playbook loop runs end to end, but only for the people who built it. A
new project gets two settings that do not fit it: a required check that
never runs there, and the template maintainers as its platform owners. The
setup failures from the first end-to-end run (no model credit, an unapproved
or wrongly scoped bot token) surface only in workflow logs, and when a loop
run fails nobody is told. Most important, code the agent writes runs on the
same runner as the step that holds the bot's publishing token. Fix these
before a team of 3-5 engineers adopts the template on 2026-12-14.
