# tools/

- **Owner:** @harbouryard/maintainers
- **Purpose:** Tools the agent calls to read or act on systems outside our own: customer tenants, third-party APIs, the internet. Model-provider calls are not tools; they stay in agent-api/.
- **Must never happen:** A tool is added without a declared risk tier.
