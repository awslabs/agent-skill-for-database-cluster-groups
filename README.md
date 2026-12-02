# Agent Skill for database cluster groups for Aurora (preview)

A database cluster group for Aurora holds a set of Aurora MySQL DB clusters, called member clusters, that you manage together. The group coordinates upgrades in waves, backups and point-in-time restores, and monitoring across its member clusters. Optional routing gives applications one routing endpoint, with data mappings that send each database or table to a member cluster, and data movement moves data between member clusters online. To learn more, see [Overview of database cluster groups for Aurora](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-what-is.html).

This [Agent Skill](https://agentskills.io) helps an AI coding agent answer questions about database cluster groups for Aurora (Aurora MySQL) and guide their operation: member clusters, the routing endpoint, data mappings, data moves, upgrades, backups and restores. It does not cover Aurora PostgreSQL or standalone Aurora MySQL clusters.

> **Preview.** Database cluster groups for Aurora are in preview and not for production workloads. Features, names and commands can change before general availability. The [AWS documentation](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups.html) is the source of truth. This is sample guidance: test it in a non-production environment, and follow your organization's security review before production use.

## What it does

- Answers questions about a database cluster group from its reference pages, and links the AWS documentation page for each topic.
- Shows where data mappings go, and how to add, change or remove one.
- Guides a data move: preconditions, preview, move, monitoring, cutover or cancel, and verification.
- Checks whether a statement, join, transaction, driver or ORM works through the routing endpoint, and explains error codes.
- Plans group upgrades in waves, group backups and point-in-time restores.
- Asks for your confirmation before every change. See [Safety](#safety).

## Install

The skill is the folder `skills/aurora-mysql-db-cluster-groups/`. Clone this repository, then copy the folder to your client's skills folder.

```bash
git clone https://github.com/awslabs/agent-skill-for-database-cluster-groups.git
cd agent-skill-for-database-cluster-groups
```

| Client | Command |
|---|---|
| Kiro | `mkdir -p ~/.kiro/skills && cp -R skills/aurora-mysql-db-cluster-groups ~/.kiro/skills/` |
| Claude Code | `mkdir -p ~/.claude/skills && cp -R skills/aurora-mysql-db-cluster-groups ~/.claude/skills/` |
| Cursor | From your project root: `mkdir -p .cursor/skills && cp -R <clone>/skills/aurora-mysql-db-cluster-groups .cursor/skills/` |
| Other Agent Skills clients | `npx skills add awslabs/agent-skill-for-database-cluster-groups` |

For one project instead of all of them, copy the folder to `.kiro/skills/` or `.claude/skills/` in the project root.

For an agent built with the [Strands Agents SDK](https://strandsagents.com/), load the skills folder with the `AgentSkills` plugin:

```python
from strands import Agent, AgentSkills

agent = Agent(plugins=[AgentSkills(skills="./skills/")])
```

If your client has no skills support, add `SKILL.md` to the agent's context as a rules file and keep the `references/` folder next to it.

Requirements: the AWS CLI or the AWS MCP Server, in a version that includes the database cluster group operations, with credentials for the account that holds your group, and a MySQL client for the SQL statements the skill shows.

To update, pull the repository, remove the installed folder and copy it again.

## Quick start

Ask your agent:

- "What would a database cluster group give our three Aurora MySQL clusters, and do our applications have to change?"
- "Where do data mappings go, and how do I map the `orders` database to member cluster `shard-2`?"
- "How do I move collocation `tenant_042` to another member cluster and check the result?"

## Safety

The skill confirms every change before it runs it and refuses high-risk operations, such as deleting a group or cancelling a data move. It shows changing SQL for you to run and runs read-only SQL only after you name a read-only MySQL option-file group. Never paste passwords, keys or tokens into the conversation. See [safety-tiers.md](skills/aurora-mysql-db-cluster-groups/references/safety-tiers.md).

## Evaluation

`evals/` holds the eval cases and a deterministic grader. See [evals/README.md](evals/README.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

See [CONTRIBUTING.md](CONTRIBUTING.md) to report a security issue. Do not open a public issue.

## License

This project is licensed under the Apache-2.0 License. See [LICENSE](LICENSE).
