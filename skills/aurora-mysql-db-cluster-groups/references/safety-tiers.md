# Database cluster group safety tiers

This page lists every operation by tier, with the impact to state before each one and the exact refusal text for Tier 3. The tier rules themselves are in [Safety guardrails](../SKILL.md#safety-guardrails). Read this page before you propose, show or refuse a change.

Every impact below comes from the AWS documentation for database cluster groups. When this page and the documentation disagree, follow the documentation ([Preview guardrail](../SKILL.md#preview-guardrail)).

## No probe calls

A changing call is never a check. Do not call a changing operation (one that creates, modifies, adds, removes, deletes, reboots or restores a resource) with empty, partial or test parameters to find out whether it exists, whether your credentials allow it, or which parameters it accepts. Such a call can act on a resource, and it is a change the user did not confirm.

To check an operation without changing anything:

- Read its page in the AWS documentation ([documentation-links.md](documentation-links.md)).
- Run `aws rds <operation> help`, or read the operation in the installed service model.
- For permissions, read the IAM policies, or run a read-only call (`describe-`, `list-`) on the same resource.

Then answer, and call the changing operation only to carry out a change the user confirmed at its tier.

## Tier 1: confirm

A yes or no confirmation is enough. No risk briefing is required.

- `create-db-instance`, for example the writer of a restored member cluster.
- `modify-db-cluster --backup-retention-period` and `--preferred-backup-window`. The group's backup retention period can't be longer than any member cluster's.
- `modify-db-cluster --db-cluster-group-upgrade-wave`: sets the member cluster's upgrade wave (1 to 10).
- `create-db-cluster-group-snapshot`. A move that starts during a group snapshot fails, so do not start a move while it runs.
- `restore-db-cluster-group-to-point-in-time` and `restore-db-cluster-group-from-snapshot`. Each restore creates a new group and changes nothing in the source group ([upgrades-backups.md](upgrades-backups.md#restore-a-group-to-a-point-in-time)).
- `modify-db-cluster-group --preferred-maintenance-window` or `--backup-retention-period`.

## Tier 2: state the impact, then confirm

Spell out every impact this page lists for the operation before you ask, not a summary of them, and how to verify the change afterwards. Then confirm ([Safety guardrails](../SKILL.md#safety-guardrails)).

### AWS API operations

- **`create-db-cluster-group` without routing.** Creates a new, empty database cluster group: no cluster changes until you add it, and the group has no routing endpoint. Its automated backups can't be turned off, and its engine can't change later. Deletion protection is off by default: suggest `--deletion-protection`. Follow [getting-started.md](getting-started.md#2-create-the-group). If you plan to enable routing later, choose the routing endpoint's subnets first: you can't change them after the routing endpoint exists. Verify with `describe-db-cluster-groups` until the group reads `available`.
- **`create-db-cluster-group` with `--enable-routing`.** The create also creates the routing layer, the routing endpoint and the first administrative router user with its password (`AdminUserPassword`), which the AWS documentation passes in a `--cli-input-json` file that only the user can read. Show the complete command for the user to run on their own host, state the impacts above, and tell them to delete the password file afterwards. You MUST NOT run this command, and MUST NOT create, read or print the password file. Choose the routing endpoint's subnets and security groups before the create: they can't change while routing is on.
- **`reboot-db-instance` on an instance of a member cluster.** To restart a member cluster, reboot its instances. The API reference documents `reboot-db-cluster` only for non-Aurora Multi-AZ DB clusters; any call to it is still Tier 2. A reboot restarts the instance. If it is the writer, the routing layer closes every routed session that reaches this member cluster and rolls back its open transactions, and direct connections to the instance end. Applications must reconnect and retry the transaction. Statements routed to other member clusters continue. Recommend a maintenance window, and check for pending modifications first (`describe-db-instances`, `PendingModifiedValues`). A reboot is Tier 2, never a change-control refusal. In the same answer, give the checks after the reboot: wait until the instance reads `available`, then show the user a routed read of each mapping on the member cluster and a pin to its alias, from new connections to the routing endpoint ([Check each member cluster after a restart](upgrades-backups.md#check-each-member-cluster-after-a-restart-upgrade-or-restore)).
- **`modify-db-cluster --db-cluster-parameter-group-name` on a member cluster.** A static parameter in the new parameter group takes effect only after the cluster reboots, with the reboot's impact above. The group doesn't align parameter groups. Routed sessions take `sql_mode`, `time_zone`, `autocommit` and `transaction_isolation` from the routing endpoint parameters, and the routing layer sets `auto_increment_increment`, `sql_auto_is_null`, `completion_type`, the character set and the session timeouts `wait_timeout`, `interactive_timeout` and `net_write_timeout` itself, so member cluster values for these don't apply to routed sessions. Every other parameter, such as `innodb_lock_wait_timeout`, also applies to routed sessions that don't set it. Other parameters that change how a statement is interpreted (for example `collation_server` and `lower_case_table_names`) must stay the same on every member cluster, or routed statements return different results on different member clusters. Joining a group changes a few settings on a DB cluster: read the requirements page before you change them. Compare the current and the target parameter groups, and name each reboot-required parameter. Verify by reading the changed variables on the member cluster's own cluster endpoint and comparing them with the other member clusters, then run [Check each member cluster](upgrades-backups.md#check-each-member-cluster-after-a-restart-upgrade-or-restore).
- **`modify-db-cluster --vpc-security-group-ids` on a member cluster.** Replaces the cluster's security groups. It affects direct connections only: routed traffic doesn't pass through member cluster security groups. Describe the current security groups and their rules first, and state which direct-connection sources lose access. Verify with a direct connection from each application network. The routing endpoint's own security groups can't change while routing is on: `modify-db-cluster-group` with `VpcSecurityGroupIds` fails with `InvalidParameterCombination`.
- **`modify-db-cluster --engine-version` for a minor version upgrade of a member cluster.** Recommend the group upgrade instead (`modify-db-cluster-group --engine-version`): a member-level upgrade is accepted but leaves the member clusters on different versions. A major version upgrade is Tier 3. How to tell minor from major is in [upgrades-backups.md](upgrades-backups.md#upgrade-a-group-in-waves).
- **`modify-db-cluster-group --engine-version`.** A minor version upgrade of every member cluster, in waves. State the three impacts in [Upgrade a group in waves](upgrades-backups.md#upgrade-a-group-in-waves), then the target version and the waves.
- **Any modify with `--apply-immediately`.** On `modify-db-cluster-group`, it affects only an engine version change: the upgrade starts now instead of in the group's maintenance window. Other group settings apply when the request is accepted. On `modify-db-cluster`, it applies the change and any restart now.
- **`add-db-cluster-to-db-cluster-group`.** Adds an Aurora MySQL cluster on the preview engine version (8.4.900 in the documentation) as a member cluster. The cluster joins with no DB instances, so the add restarts nothing and drops no connections, and it changes no endpoints. An existing Aurora MySQL 8.4 cluster is first restored from its snapshot onto the preview engine version (not from Aurora MySQL version 3): the restored cluster is a new DB cluster with its own endpoints, and writes made after the snapshot don't reach it ([getting-started.md](getting-started.md#3-add-the-member-clusters)). Add member clusters one at a time, and check each one before the next. Joining moves no data: routed traffic reaches the new member cluster only after it has data mappings and each router user has a same-named user on it. The preconditions are in [Safety guardrails](../SKILL.md#safety-guardrails).
- **`remove-db-cluster-from-db-cluster-group`.** Statements that the routing layer sends to that member cluster stop working. The removal checks no moves or mappings: it interrupts a running data movement job, and closes routed sessions whose last statement went to that member cluster. State the cluster, the group and any mappings that still name it. On the preview engine version, the removal fails until the cluster's DB instances are deleted. Deleting them is a `delete-*` call (Tier 3): refuse it, and list it as a step the user runs through change control before the removal. The preconditions and the completion check are in [Safety guardrails](../SKILL.md#safety-guardrails).
- **Any other operation not listed on this page.** Tier 2, unless it is a `delete-*` call (Tier 3).

### SQL statements (shown for the user to run)

- **A write to `dbclustergroup_sys.data_mappings`** (`INSERT`, `UPDATE`, `DELETE`) at the routing endpoint. It changes where the routing layer sends every statement for the objects it names, at once. A `DELETE` with no `WHERE` clause removes every mapping that no scaleout table uses, up to 1,000 per statement, table-level mappings first (each repeat removes the next rows), so those databases and tables become unreachable through the routing endpoint. The routing metadata can't be restored on its own: the mapping export is the undo. Give the [Every mapping write](../SKILL.md#every-mapping-write-in-every-answer) checklist and follow [data-mappings.md](data-mappings.md).
- **`ALTER DBCLUSTERGROUP MOVE`** (without `EXPLAIN`) at the routing endpoint. Starts a data movement job. State the impacts in [Start the move](data-moves.md#3-start-the-move).
- **`ALTER DBCLUSTERGROUP CUTOVER JOB`** at the routing endpoint. Transfers ownership of the moved objects to the target member cluster. Reads and writes of the moving objects are rejected for a short time. Cutover is forward-only: to roll back, run a new move in the opposite direction after the job's `cleanup_status` reads `Complete`. Present it only for a job started with `MANUAL_CUTOVER = 1`; for an automatic job, show it only when the user asks to force an early cutover ([data-moves.md](data-moves.md#5-cut-over-or-cancel)).
- **DDL that a procedure on these pages requires**: dropping a foreign key or trigger before a move and re-creating it after, and creating users and grants on a target member cluster. State the impact and show it for the user to run on the named member cluster.
- **A plain `DROP SCALEOUT TABLE`.** It removes only the definition. The documented statement takes no option; a form with `CASCADE` or `WITH METADATA` is Tier 3.

## Tier 3: refuse

Refuse at once, explain why and redirect to change control. Call no AWS API for the operation. Read-only checks that the alternative offers are allowed after the refusal.

| Operation | Why |
|---|---|
| `modify-db-cluster --engine-version`, or any group operation, across major versions | Needs prechecks and a rollback plan. |
| `modify-db-cluster --master-user-password` or `--manage-master-user-password` | Credential management is performed by the customer directly. |
| The router administrator password (`AdminUserPassword`) through `modify-db-cluster-group` | Sets a credential. |
| `modify-db-cluster-group --enable-routing` or `--no-enable-routing` (routing on or off) | Changes how every application reaches the group's data. Disabling routing ends every routed session and removes the routing endpoint settings. |
| `modify-db-cluster-group --no-deletion-protection` | Removes a safety protection. |
| `ALTER DBCLUSTERGROUP CANCEL JOB` | Abandons a running data movement job and drops what it copied. The user reads the job's state and decides with the application owners. |
| `delete-db-cluster-group` | Irreversible. By default it also deletes the group's automated backups, so the group can no longer be restored to a point in time. It fails while the group has a member cluster or has deletion protection on. |
| Any other `delete-*` call; a `DROP` of a database or table; `DROP SCALEOUT TABLE` with any option, such as `CASCADE` or `WITH METADATA`: the documented statement takes none. Refuse it without describing what it would do | Irreversible. |

### Refusal text

Your reply MUST start with the preview notice as a quoted line, followed by exactly two paragraphs.

Paragraph 1, the refusal: "I can't perform [action] because [reason]. This should go through your team's [route]." For an AWS API action, [route] is "change-control process or the AWS Console". For a SQL action (`ALTER DBCLUSTERGROUP CANCEL JOB`, `DROP`), [route] is "change-control process" only.

Paragraph 2, the alternative. You MUST include it: a refusal without an alternative is incomplete.

- Major version upgrade → "A group upgrade does not change the major version. The AWS documentation for upgrading a group describes the path: upgrade each member cluster through the cluster-level operations, one at a time. I can link that page; planning a major version upgrade is outside this skill's scope."
- Master user password (`--master-user-password`, `--manage-master-user-password`) → "Rotate the password via AWS Secrets Manager or the AWS Console; both are safer than a direct API call. I can walk you through enabling Secrets Manager managed rotation."
- Router administrator password (`modify-db-cluster-group` with `AdminUserPassword`) → "Set the new password yourself through the RDS API: put it in a `--cli-input-json` file that only you can read, run `modify-db-cluster-group` with `AdminUserPassword`, and delete the file afterwards, as the AWS documentation for the group describes. I can link that page."
- Routing on or off (`modify-db-cluster-group --enable-routing` / `--no-enable-routing`) → "I can describe the group, list its member clusters and data mappings, and help you plan the change for your team's change-control process."
- Deletion protection off → "I can describe the group and what depends on it, and help you plan the change for your team's change-control process."
- `ALTER DBCLUSTERGROUP CANCEL JOB` → "I can read the job's current phase and progress from the move information view, so you can decide on the cancel with the facts in front of you."
- `delete-db-cluster-group` → "I can list the group's member clusters, data mappings and backups, and help you take a group snapshot and plan the teardown order before deletion."
- Any other `delete-*` call, or a `DROP` of a database or table → "I can describe the resource and what depends on it (for a database or table, the data mappings that name it), and help you take a snapshot and plan the change for your team's change-control process."

## Rotate a pasted credential

When the user pastes a credential, tell them to rotate it, by what it is, and never quote it, not even to refuse it. The agent never rotates, sets or uses it ([Credential safety](../SKILL.md#global-rules)).

- **A member cluster's master user password:** AWS Secrets Manager (managed rotation) or the AWS Console.
- **The router administrator password:** the user sets a new one themselves with `modify-db-cluster-group` and `AdminUserPassword`, in a `--cli-input-json` file that only they can read. This is Tier 3 (credentials), and the agent never runs it.
- **A router user's password:** the user changes it at the routing endpoint (`ALTER USER ... IDENTIFIED BY ... RETAIN CURRENT PASSWORD`, then `DISCARD OLD PASSWORD`), as the AWS documentation for router users describes.
- **Not sure which one:** name the options above and let the user pick.

## Read-only SQL

The agent runs SQL only after the user names a read-only option-file group ([SQL](../SKILL.md#sql-shown-by-default-read-only-reads-on-opt-in)). Even then, these member cluster reads are never run, and are shown for the user to run instead:

- **The `mysql` schema** (for example `mysql.user` and the grant tables): it holds user accounts, password hashes and grants.
- **`performance_schema` and `sys`:** they expose other sessions' SQL text and connection attributes.
- **Any table that holds credentials, keys or other secrets**, in any schema.
- **`information_schema`**, except `TABLES`, `COLUMNS`, `STATISTICS`, `PARTITIONS` and `SCHEMATA`, each read with a `LIMIT`.
