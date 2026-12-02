# Glossary of database cluster groups for Aurora

Short definitions for the terms a user meets when working with a database cluster group. Each entry links to the AWS documentation page for the detail. How to write a data mapping is in [data-mappings.md](data-mappings.md).

## Group terms

### Database cluster group

A set of Aurora MySQL DB clusters that you manage as one: upgrades in waves, monitoring across the group, and group backup and restore. With routing on, the group also serves its data from one routing endpoint.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-architecture.html>

### Member cluster

An ordinary Aurora MySQL DB cluster in a group. It keeps its own writer, readers, parameter group, backups, and cluster and instance endpoints. A direct connection to its endpoints bypasses the routing layer and uses cluster names. Joining a group moves no data. A group has at most 20 member clusters by default; AWS Support can raise the quota to 1,000 ([Quotas and limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html#databaseclustergroups-limitations-quotas)).

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-architecture.html>

### Routing endpoint

The single read-write endpoint of a group with routing on. The routing layer behind it sends each statement to the member cluster that the data mappings name, and holds no table data. Read the data mappings and member cluster aliases through the group's system tables at this endpoint. Read the scaleout tables and routing functions with `SHOW SCALEOUT TABLES`, `SHOW CREATE SCALEOUT TABLE`, `SHOW SCALEOUT ROUTING FUNCTIONS` and `SHOW CREATE SCALEOUT ROUTING FUNCTION`. The routing layer answers `SELECT 1`, `SELECT VERSION()` and system-table reads itself, so they prove only the sign-in: to test routing, read a mapped table. For replica reads, use a member cluster's own reader endpoint.

The routing layer sets `sql_mode`, `time_zone`, `autocommit`, `transaction_isolation`, `auto_increment_increment`, `sql_auto_is_null`, `completion_type`, the character set and the session timeouts `wait_timeout`, `interactive_timeout` and `net_write_timeout` on every member session, so member parameter group values for these don't apply to routed sessions. Every other variable, such as `innodb_lock_wait_timeout`, takes each member cluster's own value unless the session sets it. New sessions take `sql_mode`, `time_zone`, `autocommit` and `transaction_isolation` from the routing endpoint parameters (`Parameters` in `--routing-endpoint-configuration`, a Tier 2 change). The default `sql_mode` is empty, so routed writes aren't strict: set it, for example to `STRICT_TRANS_TABLES`, there or in each session. `time_zone` defaults to `+00:00`.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-connecting.html>

## Data mappings

### Data mapping

One row in `dbclustergroup_sys.data_mappings` at the routing endpoint. It tells the routing layer which member cluster holds a database or a table, under which router name, and in which collocation. The group does not discover or place data for you: an object with no mapping is not reachable through the routing endpoint. A mapping write moves no data. It changes only where statements go. The change reaches the routing layer after a short delay. Until then, a statement can get `ERROR 1412`: retry it. Inside a transaction, a statement that needs a mapping changed after the transaction's first routed statement gets `ERROR 63928`, and the transaction rolls back: retry the whole transaction. While the group can't accept mapping changes, the routing layer keeps routing statements on the existing mappings, and a mapping write fails until it can: retry the write later. Data mappings are needed only for applications that connect to the routing endpoint.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### Where data mappings go

Rows in `dbclustergroup_sys.data_mappings`, written with `INSERT`, `UPDATE` and `DELETE` through the routing endpoint, never on a member cluster. Write them in an unpinned autocommit session with no open transaction. The full procedure is in [data-mappings.md](data-mappings.md).

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### Mapping levels

Aurora MySQL maps at two levels, plus scaleout tables:

- **Database-level.** One row places a whole database on one member cluster, and every table in it follows. Its table columns hold an empty string (`''`). It has no routing key and cannot be split across member clusters.
- **Table-level.** One row places one table. In a table-mapped database, every table the application uses needs its own row: a new table is unreachable until you map it. To add a table, write one table-level `INSERT` for it.
- **Scaleout table.** One table at the routing endpoint whose rows are spread across member tables on several member clusters by a routing key. See [Scaleout tables and routing functions](#scaleout-tables-and-routing-functions).

A database is either database-level or table-level, never both. A database that holds a scaleout table cannot be database-level. Changing a database's level replaces every mapping of that database, so never offer it as the quick fix for one unmapped table.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-mapping-levels.html>

### Router names, cluster names and aliases

- **Router names** (`router_db_name`, `router_table_name`) are the names the application uses through the routing endpoint. They are unique across the whole group. When an `INSERT` leaves them out, they default to the **cluster names** (`cluster_db_name`, `cluster_table_name`), the names on the member cluster. A name can't be empty, but an `INSERT` reads `''` in the table columns as no value, which makes a database-level row.
- **Member cluster alias** (`member_cluster_alias`) is the name of a member cluster in mappings, session pins and data moves. The group sets it when the cluster joins. Copy it from `dbclustergroup_sys.member_cluster_mappings`. Do not derive it from the DB cluster identifier.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### Collocations

A named set of objects that stay together on one member cluster and move together (also called a collocation group). Each mapping row names one in `router_collocation_group`. A collocation lives on one member cluster, and a member cluster holds many. It is the smallest unit a data move relocates, so give an object that must move by itself its own collocation, and give objects that are joined or written together the same collocation. For mapped tables, a statement or transaction over two collocations on one member cluster runs until a move separates them, then fails. On a scaleout table, a statement over two collocations fails with `ERROR 1235` even on one member cluster.

A row that names no collocation gets the member cluster alias as its collocation. Every such object on that member cluster then moves as one unit. Name a collocation in a row when the object must move by itself or apart from the other objects on that member cluster.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### Scaleout tables and routing functions

A scaleout table has one member table per collocation. Each member table is an ordinary table on a member cluster, mapped by its own table-level row. A routing function maps each routing-key value to one collocation. Tables that are joined together share one routing function and route by the same key. A statement on a scaleout table that does not carry its routing key is refused. Scaleout table names are unique across the whole group, and differ from every router table name in `data_mappings`.

Order of creation: member tables, then their table-level mappings, then the routing function, then the scaleout table. Drop in reverse order, and drop the tables created `USING ROUTING FUNCTION OF` a table before that table. A routing function has no `ALTER`. Switching a scaleout table to a new routing function is Tier 2 DDL at the routing endpoint, unpinned, outside a transaction. First give the table a member table in each collocation of the new function that it doesn't use yet (`ALTER SCALEOUT TABLE <t> ADD MEMBER <db>.<member>;`, one per statement). Then run `ALTER SCALEOUT TABLE <t> ROUTE BY KEY(<column> POSITION(<n>)) USING ROUTING FUNCTION <new_fn>;`: `ROUTE BY KEY` is required. Tables created `USING ROUTING FUNCTION OF` this table follow it to the new function, so before the switch each of them also needs a member table in every collocation of it. Switch every other table that names the old function directly, and don't query them between the switches. A switch moves no rows, and the routing layer accepts it on a table that holds rows: after the switch, a row whose key the new function sends to another collocation can't be read by its key. Switch only an empty table, and prove it empty first by counting each member table on its member cluster, through a pin or a direct connection: the routing layer can't count a scaleout table. For a table that holds rows, create a new scaleout table and fill it with a keyed backfill instead. Procedure: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-changing-routing-function.html>

During a keyed backfill, write a scaleout table only through the routing endpoint: a direct write to a member table bypasses the routing function. A pinned or direct bulk load bypasses it too, so load each member table only with the rows whose key maps to its collocation. Then, on each member cluster, count the rows that don't belong to the member table's collocation, and read a sample of keys at the routing endpoint.

Run on: routing endpoint, unpinned, outside a transaction. Tier 2 DDL: show it, don't run it.

```sql
CREATE SCALEOUT ROUTING FUNCTION function_name (param type [, param type ...])
AS PARTITION BY method (arguments)
IN TARGET COLLOCATION (
  collocation_group { VALUES IN (value [, ...]) | VALUES IN RANGE (low, { high | MAXVALUE }) } [, ...]
);

CREATE SCALEOUT TABLE table_name (
  ROUTE BY KEY (column POSITION(n) [, column POSITION(n) ...])
  { USING ROUTING FUNCTION function_name | USING ROUTING FUNCTION OF parent_table }
)
[table_option [[,] table_option] ...]
MEMBERS (
  MEMBER member_table [, MEMBER member_table ...]
);
```

`method` is `MOD`, `HASH`, `PREFIX` or `COLUMN` ([design.md](design.md#choose-a-routing-key-and-routing-function)). List one `MEMBER` (`db.table`) per collocation the function targets.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-scaleout-tables.html>

## System tables

The routing layer answers these tables itself, at the routing endpoint, in an unpinned session. A `WHERE` clause accepts one `column = 'value'` or one tuple equality, such as `WHERE (router_db_name, router_table_name) = ('app', 'orders')`. The select list takes columns (with `AS` aliases) or `COUNT(*)` alone, and `LIMIT n`, `LIMIT n OFFSET m` and `LIMIT m, n` are accepted. The routing layer refuses `AND`, `OR`, `IN`, `LIKE`, `ORDER BY`, `GROUP BY`, `DISTINCT`, functions, subqueries, joins and locking reads. `router_processlist` also accepts `!=`, `<>`, `<`, `<=`, `>`, `>=` and `AND`. A read can run inside a transaction. Read the whole table with no `LIMIT` for an export, then filter and sort in the client.

### dbclustergroup_sys.data_mappings

The data mappings, one row per database-level or table-level mapping. Columns include `cluster_db_name`, `cluster_table_name`, `router_db_name`, `router_table_name`, `member_cluster_alias`, `router_collocation_group` and `db_cluster_identifier`. `db_cluster_identifier` is read-only, and a `WHERE` on it is refused: filter by `member_cluster_alias`. The table keeps no history of changes, so export it before and after every change.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### dbclustergroup_sys.member_cluster_mappings

The member clusters, one row each: `member_cluster_alias` and `db_cluster_identifier`. Use the alias in mappings, pins and moves. Use the identifier for AWS CLI calls, endpoints and CloudWatch metrics. The group adds a row when a cluster joins. A removed member cluster keeps its row, its collocations and its mappings until a `dbclustergroup_metadata_admin` user runs `CALL dbclustergroup_sys.cleanup_member_cluster_alias('<alias>')` here, autocommit on (Tier 2). A one-row `UPDATE` renames an alias, and existing mappings follow the rename; treat it as Tier 2. Copy aliases from this table. An alias whose `db_cluster_identifier` is `NULL` belongs to a member cluster that is no longer in the group, and a cluster that is still joining is not listed until it can route.

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html>

### dbclustergroup_data_movement.move_info

The data movement jobs, including jobs that have ended. Filter on `job_id` or `status` only. While a collocation moves, and until the job's cleanup completes, writes to its mapping rows are refused. How to run and monitor a move is in [data-moves.md](data-moves.md).

Docs: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-movement.html>
