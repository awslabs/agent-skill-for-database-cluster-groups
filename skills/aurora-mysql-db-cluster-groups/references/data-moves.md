# Data moves in a database cluster group

A data movement job moves one whole collocation from a source member cluster to a target member cluster while the application keeps running. The job copies the data, keeps the target in step, cuts over, and repoints the collocation's mapping rows to the target. It drops the source copy when it completes. Run every statement on this page at the routing endpoint unless a step names a member cluster. Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-movement.html>

A move, a manual cutover and the DDL a move needs (dropping and re-creating foreign keys and triggers, creating users and grants on the target) are Tier 2, and a cancel is Tier 3 ([safety-tiers.md](safety-tiers.md)). Show SQL as the [Execution guardrails](../SKILL.md#execution-guardrails) say.

## When to move data

- One member cluster runs hotter than the others: move a collocation to a member cluster with spare capacity.
- Objects that are queried together are on different member clusters: put them in one collocation, then move it.
- To move one table out of a collocation, give its mapping row a new `router_collocation_group` with one `UPDATE` that also sets `member_cluster_alias` to its current member cluster (one mapping write, Tier 2, per [data-mappings.md](data-mappings.md)). The table stays reachable through the routing endpoint. An `UPDATE` of the row that sets only `router_collocation_group` is refused with `ERROR 64063`. Do not delete the row and insert it again: the table is unreachable through the routing endpoint between the two statements (`ERROR 1146`). Then preview the move of the new collocation with `EXPLAIN` and move it. Do not create the table on the target or add a second mapping row: the move copies the table. Split out only a table that no statement or transaction joins or writes together with the rest of the collocation (see [Check the preconditions](#1-check-the-preconditions)).

The unit of a move is a collocation, never one table. To move objects together, give them the same `router_collocation_group` first ([data-mappings.md](data-mappings.md)). A row that names no collocation is in the member cluster's default collocation, so a move of that collocation carries every such object on the member cluster.

## 1. Check the preconditions

**Constraints:**
- You MUST check that the source and the target are `available`, with no pending modification and no capacity change in progress (`describe-db-clusters`). Wait until both are. A move that starts while a member cluster is not available, for example during a group snapshot, ends `Error` in `Initializing` with `Source cluster is not active`; nothing was moved.
- You MUST check that no other job is `Running` in `dbclustergroup_data_movement.move_info`. A database cluster group runs one move job at a time, and a job stays active until its cleanup completes. A second move is refused with `ERROR 1221 Only 1 active data movement job is allowed`.
- You MUST tell the user to take a snapshot of the source member cluster first. The move drops the source copy when it completes, so the snapshot is the only copy of the source data as it was.
- You MUST check binary logging on the source over a direct connection: `SELECT @@log_bin, @@binlog_format, @@binlog_row_image, @@binlog_row_value_options, @@binlog_error_action, @@binlog_transaction_compression;`. The move is blocked unless `binlog_format` is `ROW`, `binlog_row_image` is `FULL`, `binlog_row_value_options` doesn't include `PARTIAL_JSON`, `binlog_error_action` is `ABORT_SERVER` and binary log transaction compression is off. A binary log filter that drops a moving database also blocks it, and so does a source that replicates from another server with `log_replica_updates` off. If `log_bin` is off, the job turns binary logging on with `binlog_format = ROW` for the move without restarting the writer, and turns it off again when the move ends. A long-running transaction on the source can delay the start of the move.
- You MUST tell the user to create the same-named member-cluster users and their grants on the target before the move (Tier 2 DDL on the target). A move creates no users, roles or role memberships, and routed sessions use the target's users from cutover. `PRESERVE_GRANTS_FOR = ('<user>', ...)` (comma-separated from `MANUAL_CUTOVER = 1` when you use both) copies the direct grants on the moving objects of the users and roles you name. It copies no privilege held through a role. Name each account as `'user'@'host'` (a name without a host means `'user'@'%'`). Every account you list must exist on both member clusters and hold direct grants on the moving objects, or the move fails. After the move, read the job's `warnings` in `move_info` and run `SHOW GRANTS FOR '<user>'@'<host>'` on the target over a direct connection. Grant what is missing.
- You MUST check that every `DEFINER` account of a moving view, routine, trigger or event exists on the target.
- You MUST check that the target has no database of the same name for a group mapped database by database. For a group mapped table by table, the database must exist on the target and the table must not. A move never overwrites or renames.
- You MUST tell the user that a statement or transaction that reaches this collocation and another one runs today only because both collocations are on one member cluster. After the move it fails. The preview and the prechecks check the objects, not your statements, so find such statements first, then split them per group in the application or put the objects in one collocation before the move. Every application must reach the moving objects through the routing endpoint. Inside a transaction, the refused statement (`ERROR 1235`) leaves the transaction open, so the application must run `ROLLBACK`, not `COMMIT`.
- You MUST check that the router user holds `dbclustergroup_move_admin` (or `dbclustergroup_super_admin`). It covers the preview, the move, the cutover and the cancel. It is administrative in scope: its holder can move any collocation between any member clusters of the group, including objects that another user owns. Without it, the statement is refused with `ERROR 1227` when it arrives, not partway through the job.
- You MUST export the data mappings before the move ([Export before the change](data-mappings.md#2-export-before-the-change)) for the comparison in step 6.
- You SHOULD compare the character set and collation defaults and `lower_case_table_names` on the source and the target. Table names that collide under the target's `lower_case_table_names` block the move. Routed sessions take `sql_mode` and `time_zone` from the routing endpoint parameters, so compare those two only for direct connections.
- You MUST check the collocation's size: one job moves at most 10,000 tables and 1 TiB of table data, indexes included. Split a larger collocation first.

## 2. Check the data shape, then preview the move

**Constraints:**
- You MUST run the data check on the source, over a direct connection, and decide per table before the move:
  - **Foreign keys.** A move cannot carry a foreign key in the group, or one into or out of it. Save each definition with `SHOW CREATE TABLE`, drop the constraint on the source, and re-create it on the target after the move. Each drop and re-create is Tier 2 DDL: state the impact, confirm, and show it for the user to run on the named member cluster.
  - **Triggers, for a group mapped table by table.** A trigger on a moving table fails the move. Save, drop and re-create it the same way.
  - **Views and stored routines that read a database outside the move** fail the job.
  - **Copied data.** The pre-move export below is the check that shows what differs.
- You MUST take the pre-move export on the source: for each moving table, its row count and a checksum over exact-value expressions of every column, by primary-key range on a large table. Save the values, expressions and ranges to a file for step 6.
- You MUST preview the move and show the user the result, also when the user asks to skip the preview. The preview changes nothing. Check that the statement starts with `EXPLAIN`: without it, the same statement starts a move. Run the preview, the move, the cutover and the cancel in an unpinned session, outside a transaction: inside one they return `ERROR 1179`.

```sql
-- Run on: routing endpoint. Creates no job and moves nothing.
EXPLAIN ALTER DBCLUSTERGROUP MOVE COLLOCATION `<collocation_group>` FROM `<source_alias>` TO `<target_alias>`;
```

- The preview returns one report that starts with `Status:`. `Success` means the routing layer's checks passed, not that the move will complete (see below). `Success (N warnings)` lists the warnings under `Warnings:`, and `ERROR (N errors, N warnings)` lists the causes under `Errors:`; a failing preview returns this report, not an error code. Read every warning and error before you start the move ([errors.md](errors.md#sessions-pins-and-moves)).
- Read back the `Collocation:` line and the two mapping update counts that the preview reports, and check them against the collocation's rows in your export.
- The preview runs the prechecks the routing layer can run, such as the privilege, the collocation and the member clusters. The job runs its prechecks again on the member clusters after it starts, so a clean preview does not prove that the move completes.

## 3. Start the move

**Constraints:**
- In your first answer to a move request, before any check result, you MUST state the impact (the whole collocation moves; DDL on its objects is blocked while the job runs; reads and writes of them are rejected for a short time at cutover, and open transactions on them end; the source copy is dropped at completion) and the preconditions (no other job running, same-named users and grants on the target, `binlog_format = ROW` on the source).
- Show the `EXPLAIN` preview first and the `MOVE` after it, under **Run only after you confirm:**, in the same answer. Before you tell the user to run the move, you MUST name the collocation, the source and target aliases and the objects that the mappings list for the group, restate the impact, and get confirmation (Tier 2).
- You MUST take the collocation name from `router_collocation_group` and the aliases from `member_cluster_alias`. Write all three in backticks.
- Decide on the cutover now. Automatic cutover is the default and is recommended: the job cuts over when its replication lag is at or below 1 second. You SHOULD add `MANUAL_CUTOVER = 1` only when the user must choose the cutover time.
- You MUST keep the `JOB_ID` that the statement returns. If it is lost, read it from `move_info` with `WHERE status = 'Running'`.

```sql
-- Run on: routing endpoint. Moves data. Cuts over automatically.
ALTER DBCLUSTERGROUP MOVE COLLOCATION `<collocation_group>` FROM `<source_alias>` TO `<target_alias>`;

-- Run on: routing endpoint. Moves data. The job waits in Cdc for a cutover statement.
ALTER DBCLUSTERGROUP MOVE COLLOCATION `<collocation_group>` FROM `<source_alias>` TO `<target_alias>` MANUAL_CUTOVER = 1;
```

While the job runs:

- Routed traffic keeps reaching the source copy until cutover.
- The collocation's mapping rows are locked. Mapping rows of other collocations stay writable.
- DDL on the moving objects is blocked while the job runs, with `ERROR 63927` (later engine versions return `63923`). The target copy can't be queried until the cutover completes. Run no DDL on the source member cluster from the moment you start the move.
- The user must not change `sql_log_bin` or `binlog_format` in any session on the source. Writes made with `sql_log_bin = 0` do not reach the target. Compare the target with the pre-move export to find them.

## 4. Monitor the job

**Constraints:**
- You MUST read the job's row at the routing endpoint until `status` reads `Completed`, `Error` or `Cancelled`:

```sql
-- Run on: routing endpoint. Read-only.
SELECT * FROM dbclustergroup_data_movement.move_info WHERE job_id = '<job_id>';
```

- You MUST NOT poll. Give the user this read to run, or repeat it yourself only at an interval the user agrees to ([Execution guardrails](../SKILL.md#execution-guardrails)), and stop at a final state. In the same answer, you MUST name the final states and the next step at each:
  - `Completed`: verify the target ([step 6](#6-verify-the-target)).
  - `Error`: read `errors` (below).
  - `Cancelled`: the mapping rows keep naming the source. Wait for `cleanup_status` to read `Complete` before you start a move again.
  - `Paused` is not final: the service stopped the job for a time, and the user can't pause or resume it. Read the row again at the agreed interval.
  - For a job started with `MANUAL_CUTOVER = 1`, the job waits in `Cdc`: that is when to send the cutover statement ([step 5](#5-cut-over-or-cancel)).
- You MUST read `phase` and `progress_details` for progress. `progress_details` is JSON with `PRECHECKS`, `SEEDING`, `CDC` and `CUTOVER` keys; the `CDC` key holds the replication lag. `cleanup_status` reads `NotStarted`, `InProgress`, `Complete` or `Blocked` (a member cluster has no healthy writer). The phases are `Initializing`, `Precheck`, `Seeding`, `Cdc`, then `CutoverInit` and `CutoverFlip`. On a small collocation some phases pass between two reads. `warnings` that reads `CdcConfiguration` means the job is turning on binary logging on the source; a long-running transaction on the source delays it.
- You MUST read `errors` when `status` is `Error`. A `Precheck` error names the account, object or database to fix. When `errors` names no cause that you can fix, tell the user to contact AWS Support with the job ID and the whole `move_info` row, and not to retry the move.
- After an error with a cause you fixed, you MUST wait for `cleanup_status` to read `Complete` before you start the move again. After an error in `Seeding` or later, you MUST also tell the user to compare the source with the pre-move export ([step 2](#2-check-the-data-shape-then-preview-the-move)) and fix or decide per table before a retry.
- You SHOULD treat `status` and `phase` as strings to display. Sort in the client ([System tables](glossary.md#system-tables)).
- A job's row stays readable after the job ends, so you can confirm a success or read a failure reason. Filter `move_info` on `job_id` or on `status`, one at a time. The job also emits RDS events: `aws rds describe-events --source-type db-cluster-group`.

## 5. Cut over or cancel

**Cutover.** A job started without `MANUAL_CUTOVER = 1` cuts over by itself when its replication lag is at or below 1 second. The routing layer also accepts a cutover statement for such a job, to cut over earlier with a higher lag. You MUST present the cutover statement only for a job started with `MANUAL_CUTOVER = 1`. For an automatic job, tell the user that it cuts over on its own and that they can force an earlier cutover, and show the statement only when they ask for it (Tier 2).

**Constraints:**
- You MUST read the job's `move_info` row first. The routing layer accepts a cutover only while the job is in `Cdc` and its replication lag is below `MAX_REPLICATION_LAG_SECONDS` (1 to 300 seconds, 10 when omitted). Otherwise it refuses at once. Let change capture catch up and send it again. Right after the job enters `Cdc`, a cutover is refused with `ERROR 1221` until the job reports its replication lag: retry after a few seconds. A cutover or cancel sent while another one is processed is refused with `ERROR 1297`: read `move_info` and send the cutover again only if the job is still in `Cdc`. Verify the target after the cutover ([step 6](#6-verify-the-target)).
- You MUST state that cutover is forward-only (Tier 2). To roll back, run a new move in the opposite direction.
- You MUST tell the user that reads and writes of the moving objects during the cutover pause are rejected with `ERROR 63927` (later engine versions return `63923`), not held, and that the application must retry them. The cutover also ends transactions open on the moving objects: `ERROR 1180` or `1927` (rolled back: run the transaction again; after `1927`, reconnect first), or `1317` (if the connection is open, roll back, then retry; if it closed, reconnect and rerun). The routing endpoint can also close the connection (`2013` or `2006`): reconnect, and check whether a `COMMIT` or autocommit write was applied before you retry it. A large `MAX_REPLICATION_LAG_SECONDS` lengthens the pause.
- You MUST read `move_info` after the cutover statement returns. It returns when the routing layer records the request, not when the cutover ends.

```sql
-- Run on: routing endpoint. Only for a job started with MANUAL_CUTOVER = 1.
ALTER DBCLUSTERGROUP CUTOVER JOB '<job_id>' MAX_REPLICATION_LAG_SECONDS = <seconds>;
```

**Cancel.** A cancel abandons a job before cutover. It is Tier 3: when the user asks you to cancel a job, answer with the Tier 3 refusal in [safety-tiers.md](safety-tiers.md#refusal-text). A cancel is a SQL action, so paragraph 1 names your team's change-control process only. Paragraph 2 gives its alternative (read the job's phase and progress). The preview notice comes first, above paragraph 1. When the user asks when a cancel applies, explain the rules below.

**Constraints:**
- You MUST read the job's `move_info` row first, so the user decides from its phase with the application owners.
- You MUST describe what a cancel leaves. A cancelled job reads `Cancelled`. Read `status`, `errors` and `cleanup_status` in `move_info` to confirm the outcome: a cancel in `Initializing` can also end `Error` with `Data movement job cancelled.` In `Cdc`, the job ends `Cancelled`, the target copy is dropped and the mapping rows keep naming the source. In any other phase before cutover, confirm the outcome in `move_info`. `Cancelled` can appear before the cleanup of the target ends, so wait before you start the move again.
- You MUST NOT present a cancel once the cutover has begun (`CutoverInit`, `CutoverFlip`) or after the job has ended. The routing layer refuses it. To undo a completed move, move the collocation back after its `cleanup_status` reads `Complete`.

```sql
-- Run on: routing endpoint. Before cutover only. Tier 3: the user runs it through change control.
ALTER DBCLUSTERGROUP CANCEL JOB '<job_id>';
```

## 6. Verify the target

**Constraints:**
- You MUST confirm `status = 'Completed'`, then run a routed read of an object in the group from a new connection to the routing endpoint. The new mapping can take a short time to reach the routing layer. Until then, a statement can fail with `ERROR 1412` (retry it) or, inside a transaction, `ERROR 63928` (run the whole transaction again).
- You MUST export the data mappings again and compare them with the pre-move export: only the moved collocation's `member_cluster_alias` may differ.
- You MUST compare the target with the pre-move export, over a direct connection to the target. Use the same expressions and ranges. Rows that the application wrote during the move differ by design: compare the tables and ranges that took no writes, and read the written rows back. Narrow any other difference range by range.
- You MUST re-create the saved foreign keys and triggers on the target (Tier 2 DDL, shown for the user to run on the target).
- You SHOULD tell the user that a binary log consumer that reads the source no longer sees changes to the moved objects.
- You SHOULD tell the user that routed sessions keep the `sql_mode` and `time_zone` that the routing endpoint parameters set. Direct connections to the target use the target's parameter group, so check the target's other settings that change statement results.
- You SHOULD check the source. A group mapped database by database leaves nothing there. For a group mapped table by table, drop nothing that a mapping row still names.

## Limitations

- One move job at a time per database cluster group.
- A group restore cancels a job that hasn't reached its cutover. After a restore, read `move_info` to see whether the job completed or was canceled.
- At most 10,000 tables and 1 TiB of table data per job.
- One collocation per move. A statement that moves a single table is a syntax error (`ERROR 1064`).
- A move cannot carry foreign keys, or triggers on a table-level group.
- The source and the target must be different member clusters.
