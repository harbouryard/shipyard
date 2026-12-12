# lessons/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Post-mortems that agents read in later sessions.
- **Must never happen:** A secret or real customer data copied from an incident is committed.

To write one, copy `TEMPLATE.md` to `lessons/<yyyy-mm-dd>-<slug>.md`. The loop: an incident gets a lesson and a fix, and its regression check (an eval case or a test) lands in its own pull request, apart from the fix. Agents read the lessons for the area they work in, not the whole folder.
