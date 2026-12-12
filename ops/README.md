# ops/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Deployment configuration and runbooks, once a project deploys. The template ships none: add a rollback runbook and a protected production environment before the first deployment (docs/threat-model.md).
- **Must never happen:** A secret value is committed; only names and references to the secret manager belong here.
