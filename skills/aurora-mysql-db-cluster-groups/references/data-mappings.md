# Data mappings in a database cluster group

Read this page before you show any write on `dbclustergroup_sys.data_mappings`. Give the user the checklist in [Every mapping write, in every answer](../SKILL.md#every-mapping-write-in-every-answer) in the same answer. The steps below give the detail for each checklist item. Run every statement on this page at the routing endpoint unless a step names a member cluster. Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

A mapping write is Tier 2 ([Safety guardrails](../SKILL.md#safety-guardrails)). Show SQL as the [Execution guardrails](../SKILL.md#execution-guardrails) say.

## 1. Prepare the session

**Constraints:**
- You MUST connect to the routing endpoint as a router user that holds `dbclustergroup_metadata_admin` (or `dbclustergroup_super_admin`).
- You MUST use an unpinned session (query routing mode). A pinned session sends the statement to the member cluster instead of the routing layer.
- You MUST run each mapping write with `autocommit = 1` and no open transaction. A write after `BEGIN`, `START TRANSACTION` or with `autocommit = 0` is refused with `ERROR 1235` and writes nothing. Some drivers, such as PyMySQL, turn autocommit off by default, so run `SET autocommit = 1` first.
- You MUST check that no data movement job is running for the collocation you change, in `dbclustergroup_data_movement.move_info`. A move locks its collocation's mapping rows until its `cleanup_status` reads `Complete`: a write to them fails with `ERROR 1205`.

## 2. Export before the change

**Constraints:**
- You MUST save `SELECT * FROM dbclustergroup_sys.data_mappings` and `SELECT * FROM dbclustergroup_sys.member_cluster_mappings` to a file, with each `SHOW CREATE SCALEOUT ROUTING FUNCTION` and `SHOW CREATE SCALEOUT TABLE`. List their names with `SHOW SCALEOUT ROUTING FUNCTIONS` and `SHOW SCALEOUT TABLES`. No API restores the data mappings on their own, and a group restore brings them back only in a new group, so this export is your undo.
- You MUST tell the user to store the export where only administrators can read it, encrypted at rest. It holds routing metadata, not table data.

The routing layer refuses `ORDER BY`, `AND` and the other clauses that [System tables](glossary.md#system-tables) lists, so sort and filter the rows in the client. Read each table with one `SELECT` and no `LIMIT`, so that the export is complete. To read one row, use a tuple equality: `WHERE (router_db_name, router_table_name) = ('<db>', '<table>')`.

## 3. Check every member cluster the change names

**Constraints:**
- You MUST check that each member cluster the change names answers a pin, in a separate session, with no default database selected:

```sql
-- Run on: routing endpoint, outside a transaction, in a separate session.
SET SESSION router_cluster_pin = '<member_cluster_alias>';
SET SESSION router_cluster_pin = DEFAULT;
```

- You MUST NOT write the mapping while a named member cluster does not answer.
- You MUST check that the database or table exists on its member cluster, over a direct connection to that member cluster's cluster endpoint. Create it there first if it does not. The routing layer does not create objects.

## 4. Write one row per statement

**Constraints:**
- You MUST classify each write as Tier 2, state the rows and the objects that become reachable or unreachable, and get confirmation before you show it as the next statement to run.
- You MUST put rows that must appear together in one multi-row `INSERT`, which applies all its rows or none: for example, the table-level rows that replace a database-level row. Otherwise write one row per `INSERT`, `UPDATE` or `DELETE`. One statement changes at most 1,000 mappings, and a larger one is refused and writes nothing. Check each result and stop at the first refused write. Nothing else rolls back, so plan the order so that each intermediate state routes correctly.
- You MUST set `router_collocation_group` explicitly in every `INSERT`. Leave out `db_cluster_identifier`, which is read-only. Quote every value as a string.
- A collocation name can contain letters, digits, `_`, `$` and `-`, and is case-sensitive. A database or table name can't be empty or contain a period, white space, a quote or backtick, a backslash, a comma, `(`, `/*`, `*/`, a control character or a character above U+FFFF, and fits 64 characters. The system table names are reserved.
- You MUST map application databases only. You MUST NOT map a system schema (`mysql`, `sys`, `performance_schema`, `information_schema`).
- You MUST give every `DELETE` a `WHERE` clause that matches exactly one row, by router name, also when the user wants to clear a whole collocation or rebuild all routing. When you show a `DELETE`, tell the user in the same answer that a `DELETE` with no `WHERE` clause removes every mapping that no scaleout table uses (up to 1,000 per statement, table-level mappings first, and each repeat removes the next rows, with warning `1105` while rows remain), and that they need to export the mappings again after it runs and compare the two exports. Copy the `-- WARNING` comment of the `DELETE` template below into the statement you show. A `DELETE` leaves the object on its member cluster. When the object itself will be dropped, delete its mapping first, so that no mapping names a missing object.
- You SHOULD repoint a whole collocation with one `UPDATE ... WHERE router_collocation_group = '<collocation_group>'`, and only after a checked copy of every object in it is on the target member cluster. A scaleout table's member table moves only with its whole collocation: by a data move ([data-moves.md](data-moves.md)), or by this repoint after a checked copy. An `UPDATE` that breaks a scaleout table's placement is refused (`ERROR 64024`, `64065` or `64066`). Count the collocation's rows in the export first, and check that the `UPDATE` affects exactly that many.
- When you show a repoint, an undo included ([step 5](#5-export-after-the-change-and-verify)), you MUST include this sentence for the user: "A repoint moves a whole collocation: an `UPDATE` that changes only `member_cluster_alias` is refused unless its `WHERE` is `router_collocation_group = '<collocation_group>'` (`ERROR 64043`). To move one mapping, set `router_collocation_group` and `member_cluster_alias` together in one `UPDATE` of its row." Copy the `-- CAVEAT` comment of the matching template below into the statement you show. To give an object a new collocation on its current member cluster, set `member_cluster_alias` to that member cluster, as [data-moves.md](data-moves.md#when-to-move-data) describes: an `UPDATE` of its row that sets only `router_collocation_group` is refused with `ERROR 64063`, and one that names an existing collocation on another member cluster with `ERROR 64062`. You MUST NOT delete the row and insert it again: the object is unreachable through the routing endpoint between the two statements.
- To rename a collocation, show one `UPDATE` with `WHERE router_collocation_group = '<collocation_group>'` that sets only `router_collocation_group` (template below). It moves no data, keeps the collocation on its member cluster, and changes every row of it: check that the rows affected equal the collocation's rows in the export. Routing functions that target the collocation follow the rename. Collocation names are case-sensitive.
- To point a router name at another database or table on the same member cluster, `UPDATE` its row in place with `SET cluster_db_name` or `SET cluster_table_name` (template below). Don't delete the row and insert it again: the router name has no mapping between the two writes.
- In a table-mapped database, add a new table with one table-level `INSERT`. You MUST NOT offer a switch to database-level mapping as a shortcut: a change of level replaces every mapping of the database. Show that `INSERT` in your first answer, with the names from the question filled in and `<member_cluster_alias>` and `<collocation_group>` as placeholders, together with the checklist. Confirmation gates running the statement, not showing a template.

```sql
-- Run on: routing endpoint. Database-level mapping (no table columns).
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
INSERT INTO dbclustergroup_sys.data_mappings
  (cluster_db_name, router_db_name, member_cluster_alias, router_collocation_group)
VALUES ('<cluster_db>', '<router_db>', '<member_cluster_alias>', '<collocation_group>');

-- Run on: routing endpoint. Table-level mapping.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
INSERT INTO dbclustergroup_sys.data_mappings
  (cluster_db_name, cluster_table_name, router_db_name, router_table_name,
   member_cluster_alias, router_collocation_group)
VALUES ('<cluster_db>', '<cluster_table>', '<router_db>', '<router_table>',
        '<member_cluster_alias>', '<collocation_group>');

-- Run on: routing endpoint. Repoint a whole collocation. Moves no data.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
-- CAVEAT: this changes every row of the collocation. Copy and check every object in it on the target first.
UPDATE dbclustergroup_sys.data_mappings
   SET member_cluster_alias = '<member_cluster_alias>'
 WHERE router_collocation_group = '<collocation_group>';

-- Run on: routing endpoint. Move one mapping to its own collocation. Moves no data.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
-- CAVEAT: set both columns together. <collocation_group> is a new collocation, or one already on <member_cluster_alias>.
UPDATE dbclustergroup_sys.data_mappings
   SET router_collocation_group = '<collocation_group>', member_cluster_alias = '<member_cluster_alias>'
 WHERE (router_db_name, router_table_name) = ('<router_db>', '<router_table>');

-- Run on: routing endpoint. Rename a collocation. Moves no data; the collocation stays on its member cluster.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
-- CAVEAT: this changes every row of the collocation. The rows affected must equal its rows in the export.
UPDATE dbclustergroup_sys.data_mappings
   SET router_collocation_group = '<new_collocation_group>'
 WHERE router_collocation_group = '<collocation_group>';

-- Run on: routing endpoint. Point a router name at a renamed table on the same member cluster. Moves no data.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
UPDATE dbclustergroup_sys.data_mappings
   SET cluster_table_name = '<new_cluster_table>'
 WHERE (router_db_name, router_table_name) = ('<router_db>', '<router_table>');

-- Run on: routing endpoint. Remove one table-level row. The table on the member cluster is untouched.
-- Session: unpinned, autocommit = 1, no open transaction. Export the mappings before and after, and compare.
-- WARNING: a DELETE without this WHERE clause removes every mapping that no scaleout table uses,
-- up to 1,000 per statement, table-level mappings first; each repeat removes the next rows.
DELETE FROM dbclustergroup_sys.data_mappings
 WHERE (router_db_name, router_table_name) = ('<router_db>', '<router_table>');
```

## 5. Export after the change and verify

**Constraints:**
- You MUST export the same tables again and compare the two exports row by row. Only the rows you meant to change may differ. If any other row differs, stop and find out why.
- You MUST run one routed read per changed router name, from a new connection to the routing endpoint.
- You MUST tell the user that a statement routed on the old mapping can fail with `ERROR 1412`: the transaction stays open, so the application retries the statement, or rolls back and retries the whole transaction. Inside a transaction it can instead fail with `ERROR 63928`: the whole transaction was rolled back, so the application runs it again from the start.
- To undo a change, take the values from the pre-change export. Each undo is a Tier 2 mapping write that you show for the user to run, followed by the export comparison above. A change that deleted a row and repointed another is undone with both:
  - **A deleted row:** `INSERT` it again, one row per statement. An `INSERT` reads the `''` table columns of a database-level row as no value, so replay them as exported. Leave out `db_cluster_identifier`, which is read-only.
  - **A repointed row:** the row still exists, so an `INSERT` is refused. A repointed collocation goes back with the collocation `UPDATE` template in [step 4](#4-write-one-row-per-statement), with the exported `member_cluster_alias`. A row that moved to a new collocation goes back with the one-mapping `UPDATE` template there, with both exported values. To undo a data move of a scaleout table's collocation, move it back with a data move ([data-moves.md](data-moves.md)).
- If there is no export, find the member cluster that holds the data over a direct connection to each member cluster's cluster endpoint, and point the row back to that alias the same way. In every undo answer, you MUST include the repoint sentence from [step 4](#4-write-one-row-per-statement) and the `ERROR 1412` and `ERROR 63928` retry warning above.
