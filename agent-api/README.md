# agent-api/

- **Owner:** @harbouryard/maintainers
- **Purpose:** The agent service: workflow, model steps and API. It is the only place that calls the model provider, through one client module.
- **Must never happen:** Code here calls any external system other than the model provider directly instead of through tools/.
