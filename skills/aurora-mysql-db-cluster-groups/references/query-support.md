# Database cluster group query support

Read this page when the user asks whether a statement, transaction, driver or ORM works through the routing endpoint. Through the routing endpoint, each statement and each transaction runs on exactly one member cluster. Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-queries.html>

## How to answer "will this query work?"

1. Find each object the statement names and how it is placed: a database-level mapping, a table-level mapping or a scaleout table (`dbclustergroup_sys.data_mappings`, `SHOW SCALEOUT TABLES`).
2. Decide whether every object resolves to the same member cluster, using the sections below.
3. If the user has a group, give them `EXPLAIN <statement>` to run at the routing endpoint in an unpinned session. Its first row comes from the routing layer and names the target member cluster. Only the default `TRADITIONAL` format carries that row. The statement doesn't run. `EXPLAIN ANALYZE` runs the statement on the member cluster and carries no routing details, so you MUST NOT suggest it to check routing.
4. Answer with the result and, for a refused statement, its error and the fix: add the routing key, split the statement, or run it in a pinned session or on a direct connection.

When the routing layer can't resolve a statement to one member cluster, it refuses it with `ERROR 1235 (42000)`, runs it on no member cluster and returns no partial result. One code covers several causes, so read the message text ([errors.md](errors.md)). A statement the routing layer can't parse returns `ERROR 1064`.

## Statements on one collocation

| Statement | Database-level mapping | Table-level mapping | Scaleout table |
|---|---|---|---|
| `SELECT`, subqueries, CTEs, `UNION`, `INSERT`, `UPDATE`, `DELETE`, `REPLACE` | Works. Any predicate routes | Works when every table it names is on one member cluster | Works only with the routing key as `=` or `IN` on literals |
| `LOAD DATA` | Works | Works | Not through the routing endpoint |
| `CALL` | Works (sent to the procedure's database) | Refused | Check on a test group: run the `CALL` at the routing endpoint, unpinned, and read the error |
| Prepared statements | Work | Work | Work, routed by the key bound for each execute |
| `LOCK TABLES` | Works when every table is on one member cluster | Same | Refused |

## Scaleout tables and the routing key

**Constraints:**
- Only `=` and `IN` on literal values resolve the routing key. Under a `COLUMN` routing function with `VALUES IN RANGE`, a range or `BETWEEN` on an integer, `DATE`, `DATETIME` or `TIMESTAMP` key also resolves when one collocation holds the whole range. Any other range, `LIKE`, `IS NULL`, `<>`, `NOT IN`, and a function or arithmetic on the key column don't. For a range under another routing function, list the keys with `IN` when they resolve to one member cluster, or run one query per member cluster and combine the results in the application. With a multi-column key, every key column must appear.
- A statement with no usable key is refused before any member cluster runs it. The routing layer never fans it out.
- An `INSERT` needs the key in its column list. A multi-row `INSERT` whose rows resolve to more than one member cluster is refused: group rows by member cluster. `INSERT ... SELECT` and `INSERT ... SET` into a scaleout table are refused: use `VALUES`.
- An `UPDATE` of the routing key column is refused, also when the new value maps to the same member cluster. Delete and re-insert the row.
- The key value MUST be in the statement: a literal, or a call to `CAST`, `CONVERT(x USING utf8mb4)`, `MOD`, `CONCAT`, `CONCAT_WS`, `HEX` or `BIN_TO_UUID` (with a 16-byte hexadecimal literal and an optional integer swap flag) whose arguments are literals or such calls. `UUID()` is also accepted: the routing layer computes it once and sends that value. Arithmetic (also inside `MOD`), the `%` operator, other functions, subqueries, `NULL`, `DEFAULT`, a hex or bit literal as the key itself and a user variable are refused: compute the value in the application and pass a literal.
- A view over a scaleout table and `LOCK TABLES` on one are refused. Query the base table with the key.
- In `information_schema`, a scaleout table shows the values of one member table, so its `TABLE_ROWS` and sizes aren't totals. `SHOW CREATE TABLE`, `SHOW COLUMNS`, `SHOW INDEX` and `DESCRIBE` on it fail with `ERROR 1146` unless `scaleout_tables_preferred_member` names a member table. Use `SHOW CREATE SCALEOUT TABLE` instead.

```sql
-- Run on: routing endpoint. app.orders is a scaleout table routed by tenant_id.
SELECT * FROM app.orders WHERE tenant_id = 42 AND order_id = 7;   -- routes
SELECT * FROM app.orders WHERE order_id = 7;                      -- refused: no routing key
```

## Joins

| Join | Result |
|---|---|
| Tables (database-level or table-level) all on one member cluster | Runs on that member cluster |
| Scaleout tables whose keys resolve to one member cluster, a key in `WHERE` carried to the others by `ON` equalities on the key column, or a self-join on the key | Runs |
| A scaleout table and a table with a table-level or database-level mapping | Refused. Split the statement |
| Objects on different member clusters | Refused. Run one query per member cluster and combine the results in the application |

Two collocations on the same member cluster join today but fail after a move separates them. Place what joins together in one collocation ([design.md](design.md)). Foreign keys hold only within one member cluster.

## Transactions

**Constraints:**
- A transaction binds to the member cluster of its first routable statement, not `BEGIN`. A later statement for another member cluster is refused with `ERROR 1235`. Only that statement is refused: the transaction stays open, and a `COMMIT` keeps the earlier statements. You MUST tell the user to send `ROLLBACK` when the transaction must apply all or nothing.
- With `autocommit = 0`, a session counts as an open transaction. Some drivers turn autocommit off by default.
- `SET TRANSACTION ISOLATION LEVEL` goes before `BEGIN`. After `BEGIN` it fails with `ERROR 1568`.
- `COMMIT AND CHAIN`, `ROLLBACK AND CHAIN`, `BEGIN` while a transaction is open, and `completion_type = CHAIN` keep the next transaction on the same member cluster. Set `completion_type` to `NO_CHAIN` to let the next transaction bind elsewhere.
- XA statements are refused unless the session is pinned. `START TRANSACTION WITH CONSISTENT SNAPSHOT` is refused before the transaction binds.
- Mapping writes, user and grant statements, and DDL MUST run outside a transaction.
- The group gives no atomic write and no point-in-time view across member clusters. Replace a transaction across member clusters by keeping the rows on one member cluster, or by one transaction per member cluster with idempotency keys and reconciliation in the application.

## Table-less statements, SHOW and catalog reads

The Answer column says what answers each statement in an unpinned session. A statement the routing layer answers itself reaches no member cluster, so its success proves only the sign-in: to test routing, read a mapped table. In a pinned session, all of these pass through to the member cluster.

| Statement | Answer |
|---|---|
| `SELECT 1`, `SELECT DATABASE()`, `NOW()`, `USER()`, `CONNECTION_ID()`, `UUID()` and a fixed set of functions | The routing layer. `DATABASE()` returns the router name |
| `SELECT VERSION()`, `@@version`, `@@lower_case_table_names` | The routing layer. The version is the MySQL part of the group's minimum engine version. Read member versions from `describe-db-clusters` |
| `SELECT @@<variable>`, `SHOW VARIABLES` | The session state the routing layer tracks |
| `SHOW DATABASES`, `information_schema` for mapped objects | By router name. For a scaleout table, see above |
| `SHOW TABLES` | In a database mapped table by table, the routing layer lists the mapped tables by router name. Under a database-level mapping, it sends the statement to the member cluster that holds the database, and the result uses that member cluster's names |
| `SHOW TRIGGERS`, `SHOW EVENTS`, `SHOW CREATE VIEW`, `SHOW CREATE PROCEDURE`, `SHOW CREATE FUNCTION`, `SHOW CREATE TRIGGER`, `SHOW CREATE EVENT`; `information_schema` `TRIGGERS`, `EVENTS`, `PARTITIONS`, `VIEW_TABLE_USAGE` and the privilege and role views | Refused (`ERROR 1235`). Pin the session, or read them on the member cluster |
| `SHOW COLUMNS`, `SHOW INDEX`, `SHOW CREATE TABLE`, `SHOW CREATE DATABASE`, `SHOW TABLE STATUS` | The member cluster that holds the object, with cluster names. `SHOW CREATE DATABASE` and `SHOW TABLE STATUS` are refused when the database spans member clusters |
| `SHOW GRANTS` | Router users and routing layer privileges |
| `SELECT LAST_INSERT_ID()`, `ROW_COUNT()`, `FOUND_ROWS()`, `SHOW WARNINGS` | The member cluster that ran the previous statement. Send them right after it |
| `KILL QUERY`, `KILL CONNECTION` | Sessions at the routing endpoint |
| `SHOW STATUS`, `SHOW GLOBAL STATUS` | Column names, no rows |
| `performance_schema` | Refused (`ERROR 1235`). Pin the session, or read it on the member cluster |
| `SHOW ENGINE INNODB STATUS` and any other `SHOW` the routing layer doesn't answer | Refused. `SHOW ENGINES` and the binary log and replica `SHOW` statements return `ERROR 1105`. Pin the session to the member cluster |
| `SHOW PROCESSLIST` | Refused (`ERROR 1235`). Read `dbclustergroup_sys.router_processlist` |
| `SELECT 1+1`, `SELECT 'x'`, `DO 1`, `SELECT SLEEP(1)`, `GET_LOCK()` with no table | Refused (`ERROR 1235`). For a pool health check, use a statement on a mapped table, such as `SELECT 1 FROM <router_db>.<router_table> LIMIT 1`: a bare `SELECT 1` checks only the connection to the routing layer, one of the [scheduled checks](monitoring.md#client-side-checks) |

## Session variables

**Constraints:**
- The routing layer buffers every session variable that a session sets, and its user variables, and replays them on each member session that the session uses, for example `SET NAMES` with a utf8mb4 character set, `autocommit`, `sql_mode`, `time_zone`, `transaction_isolation`, `wait_timeout`, `innodb_lock_wait_timeout`, `lock_wait_timeout`, `max_execution_time` and `optimizer_switch`. Each member cluster enforces them.
- `SET GLOBAL` of an engine variable and assignments to `@@GLOBAL.`, `@@PERSIST.` and `@@PERSIST_ONLY.` variables are refused with `ERROR 1235`, and `SET PERSIST` and `SET PERSIST_ONLY` with `ERROR 1064`. Change global values in each member cluster's parameter group (Tier 2), and keep them the same across the group.
- The routing layer sets `sql_mode`, `time_zone`, `autocommit`, `transaction_isolation`, `auto_increment_increment`, `sql_auto_is_null`, `completion_type`, the character set and the session timeouts `wait_timeout`, `interactive_timeout` and `net_write_timeout` on every member session. Member cluster parameter values for these don't apply. Other unset variables, such as `innodb_lock_wait_timeout`, take each member cluster's own value.
- A new session starts from the routing endpoint parameters: `autocommit = 1`, `REPEATABLE-READ`, an empty `sql_mode` (routed writes aren't strict) and `time_zone` `+00:00`. A change applies to new connections only. You MUST tell the user to set `sql_mode` (for example `STRICT_TRANS_TABLES`) and `time_zone` in the routing endpoint parameters (a group modification, Tier 2) or in each session, and to set the member clusters the same for direct connections.
- Some bad values, such as an invalid `time_zone`, fail at the `SET`. Others fail when the next statement reaches a member cluster, which checks the variables it owns. Every later routed statement then fails until the user resets the connection or reconnects.
- Routing layer variables: `router_cluster_pin` (pin), `scaleout_tables_preferred_member` (catalog reads of a scaleout table), and `dbclustergroup_explain_routing_details` (routing rows in `EXPLAIN`, on by default).
- `SET ROLE` is refused with `ERROR 1235` and `SET DEFAULT ROLE` with `ERROR 1064`. Any character set outside the utf8mb4 family is refused with `ERROR 1115`.

## Other statements refused in a routed session

DDL (except the `SCALEOUT` statements and account management), `TRUNCATE`, `RENAME TABLE`, `DO`, `HANDLER`, `HELP`, `FLUSH`, XA, compound statements, `performance_schema` reads, and plugin and component statements are refused with `ERROR 1235`. Run them in a pinned session or on a direct connection with cluster names. A request with several statements runs them one at a time, each routed on its own, with the driver's multi-statements option (up to 256). Without it, the request returns `ERROR 1064`.

## Drivers, ORMs and tools

Applications connect with standard MySQL drivers and pools. Settings to give the user:
- TLS required and a utf8mb4 character set in the driver.
- For a scaleout table, the routing key sent as a literal. Text and server-side prepared statements both work: each execute routes by the key bound for it. In a pinned session, a binary-protocol statement prepared before the pin returns `ERROR 1235`, and a text `PREPARE` that can't run on the pinned member cluster returns `ERROR 4163`: prepare it again after the pin. Send `BEGIN` and `COMMIT` as text, not prepared.
- Unpinned, server-side cursors (`COM_STMT_FETCH`), long data and a reset (`COM_STMT_RESET`) of a statement the routing layer has sent to a member cluster are refused: turn off a driver setting that resets before every execute.
- Protocol compression off. Connection reset and user switching (`COM_CHANGE_USER`) work through the routing endpoint. Query attributes aren't supported.
- Keys generated in the application (for example UUIDs), not `AUTO_INCREMENT`: each member cluster counts on its own, so values can repeat across member clusters. A driver that reads `auto_increment_increment` or `sql_mode` once at connect reads the routed values: 1 and the routing endpoint parameter.
- A unique key holds across a scaleout table only when it includes every routing key column.

| Work | Connection |
|---|---|
| ORM runtime reads and writes | Routing endpoint |
| Schema changes, introspection and validation (for example Hibernate validate, TypeORM synchronize, GORM AutoMigrate) | A pinned session or a direct connection, on each member cluster |
| Mapping, routing function and scaleout table changes | Routing endpoint, unpinned, outside a transaction |
| Flyway, Skeema, online schema change tools, `mysqldump`, binlog change data capture, monitoring | Each member cluster |

Check the driver, ORM or tool against the suggested versions and settings on the AWS page *Drivers, ORMs, and tools* ([documentation-links.md](documentation-links.md)). Tell the user to run the application's own workload through the routing endpoint on a non-production group before routing production traffic.
