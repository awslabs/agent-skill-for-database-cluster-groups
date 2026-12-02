# Designing data placement in a database cluster group

Read this page when the user decides how to place data behind the routing endpoint: which mapping level, which collocations, whether to use a scaleout table and which routing key. Plan placement before loading data: the service doesn't rebalance data, and changing a placement after data exists takes a data move. Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-mapping-levels.html>

## Two starting points

| Starting point | What the user does |
|---|---|
| Data already split across Aurora MySQL clusters by the application or a proxy | Restore a snapshot of each cluster onto the preview engine version (not from Aurora MySQL version 3), add the restored clusters, and describe the split with mappings. Each restored cluster is a new DB cluster with its own endpoints, and writes after the snapshot don't reach it ([onboard-existing-shards.md](onboard-existing-shards.md)) |
| One workload that must scale out beyond one cluster | Choose a routing key and a placement first, then adopt it in stages. The group doesn't split a cluster for the user |

Through the routing endpoint each statement and transaction runs on one member cluster. Queries without the key, transactions across key values, uniqueness across member clusters, and joins, aggregates or foreign keys across member clusters need application changes first ([query-support.md](query-support.md)).

## Choose the mapping level

| Choose | When | Trade-off |
|---|---|---|
| Database-level mapping | The workload is already scoped by database (per tenant or per domain), each database fits one member cluster, and statements across databases are rare | No routing key. The widest SQL in a routed session (joins, subqueries, CTEs, transactions, savepoints, prepared statements). The database moves whole and can't be spread |
| Table-level mapping | Tables of one database must sit on different member clusters or move on their own | A table moves on its own only when it has its own collocation. A statement runs only when every table it names is on one member cluster. `CALL` is refused |
| Scaleout table | The rows of one table must span member clusters, and every statement on it carries one high-cardinality key as `=` or `IN` | The only way to spread one table's rows. Every statement needs the key. Built over table-level mappings |
| Both | Most databases fit database-level mappings, and one or two tables outgrow a member cluster | Keep the scaleout table in its own database |

Work through these questions in order for each object:
1. Does the whole object fit on one member cluster? Map it with a data mapping.
2. Must one table's rows span member clusters? Use a scaleout table.
3. Must the object move on its own, or stay with related objects? Give it its own collocation, or share one.
4. Map at the coarsest level that expresses the intent. A database-level mapping collocates everything in the database.

**Constraints:**
- A database that holds a scaleout table can't also have a database-level mapping.
- Changing a database from database-level to table-level mappings is a replacement: one `DELETE` of the database-level row, then one or more multi-row `INSERT`s of every table (one statement writes at most 1,000 mappings), in that order. The database's tables are unreachable through the routing endpoint between the `DELETE` and the last `INSERT` (`ERROR 1146`), so traffic to it stops first. Follow [data-mappings.md](data-mappings.md).
- You MUST NOT offer a level change as a shortcut for adding one table to a table-mapped database ([data-mappings.md](data-mappings.md#4-write-one-row-per-statement)).
- Create the object on its member cluster before mapping it. The routing layer doesn't discover objects or check a mapping against the member cluster.

## Choose collocations

A collocation is a named set of tables and key values that stay on one member cluster and move together. A data move never divides one, so collocations decide how finely the user can rebalance later.

**Constraints:**
- Put objects that the application joins or writes together, or links by foreign keys, in one collocation. For mapped tables, two collocations on one member cluster still join today, and fail after a move separates them. On a scaleout table, a statement over two collocations fails with `ERROR 1235` even on one member cluster.
- Give each object that may move alone, such as one database per tenant, its own collocation when its mapping is created. To split an object out of a shared collocation later, use one `UPDATE` of its mapping row that sets the new `router_collocation_group` and its current `member_cluster_alias` together ([data-moves.md](data-moves.md#when-to-move-data)); an `UPDATE` of that row that sets only the collocation is refused with `ERROR 64063`.
- A mapping with no collocation gets the member cluster alias as its collocation, which collocates everything on that member cluster. Name a collocation on every row when objects must move separately.
- Keep each collocation within what one move carries: at most 1 TiB of table data, indexes included, and 10,000 tables. A table that will outgrow those limits needs a scaleout table from the start.
- Never reuse a collocation name on a second member cluster. The first mapping that names it fixes its member cluster.
- For scaleout tables, create more collocations than member clusters now: a scaleout table spreads over no more member clusters than its routing function has collocations, and a routing function has no `ALTER`. Each collocation needs one member table per scaleout table in it, so don't create more than needed.
- Every scaleout table in one collocation uses the identical routing function (`ROUTE BY KEY`, or `USING ROUTING FUNCTION OF` for a dependent table).

## Choose a routing key and routing function

| Question | Good candidate | Bad candidate |
|---|---|---|
| Do the busiest statements filter on it with `=` or `IN`? | Every statement on the table already does | Some statements omit it |
| How many distinct values? | Many more than the planned collocations | A handful, such as a status or a plan |
| How are rows and load spread? | No value or narrow range dominates | A few values hold most rows or traffic |
| Does a row's value change? | Never | It is edited, such as an owner |
| Type | One the routing function accepts (table below), such as an integer, or a character type under `HASH` | Floating point, binary, JSON, or nullable |

**Constraints:**
- The key column can't be updated, and the routing function has no `ALTER` statement, so choose both before creating the table. For an integer key, declare `BIGINT` in the routing function and every member table.
- The application MUST write the key. A generated or `AUTO_INCREMENT` column can't be the key. Aurora MySQL accepts no UUID type for a key: store a UUID in a character column and route it under `HASH`.
- Every table a tenant owns carries the root key (for example `tenant_id`), non-nullable, with one type and collation, and child tables inherit the parent's function with `USING ROUTING FUNCTION OF`. Give child tables that carry only their parent's ID the root key too, so that they route with the root.
- A unique key holds across a scaleout table only when it includes every routing key column.
- Keep one collation for a character key on every member cluster. A `TIMESTAMP` key routes by its UTC instant: keep each session's `time_zone` at UTC or a fixed offset (routed sessions start at the `time_zone` routing endpoint parameter, `+00:00` by default).
- Measure candidate keys on an Aurora clone, never on the production writer.

| Function | Places a key by | Fits |
|---|---|---|
| `MOD(key, n)` | `key % n`, which keeps the key's sign (`-(n-1)` to `n-1`), with each collocation listing remainders in `VALUES IN` (or a range in `VALUES IN RANGE`). List the negative remainders if keys can be negative | A high-cardinality integer key, or an application that already routes by key modulo n. The divisor is fixed |
| `HASH('<algorithm>', key [, key ...])` | The routing layer's hash (0 to 9223372036854775807) of one or more key columns, each collocation taking one `VALUES IN RANGE` of hash values, from 0 to `MAXVALUE` with no gap. The algorithm is one of six lowercase names: `cityhash`, `xxhash` and `md5` hash a character key under its collation; `cityhash_normalized`, `xxhash_normalized` and `md5_normalized` lowercase it and remove white space and accents, so use them only with a binary collation | Integer, `CHAR`, `VARCHAR` or `TEXT` keys, multi-column keys, and `DATE`, `DATETIME` or `TIMESTAMP` keys |
| `PREFIX(key, '<delimiter>', depth)` | The key up to the end of its depth-th segment, matched against `VALUES IN` prefixes or one `VALUES IN RANGE` of prefixes | `CHAR`, `VARCHAR` or `TEXT` keys with a fixed leading segment, such as a region or tenant path |
| `COLUMN(key)` | The key value itself, in `VALUES IN` lists or `VALUES IN RANGE` ranges (the last may end at `MAXVALUE`). The only function that routes a range predicate | Integer, `CHAR`, `VARCHAR`, `DATE`, `DATETIME` or `TIMESTAMP` keys placed by value or range |

`VALUES IN RANGE (low, high)` includes both bounds, under every function. Ranges can't overlap or share a bound: `CREATE SCALEOUT ROUTING FUNCTION` refuses them with `ERROR 1493`. Start each integer range at the previous high value plus 1. Only the last range can end at `MAXVALUE`. For example, a `HASH` function over two collocations (shown for the user to run, at the routing endpoint, after data mappings create `C1` and `C2`):

```sql
CREATE SCALEOUT ROUTING FUNCTION tenant_fn(tenant_id BIGINT) AS
  PARTITION BY HASH('cityhash', tenant_id)
  IN TARGET COLLOCATION (
    C1 VALUES IN RANGE (0, 4611686018427387903),
    C2 VALUES IN RANGE (4611686018427387904, 9223372036854775807)
  );
```

The routing layer doesn't check that every key has a route: cover every remainder, hash value, prefix or key value the rows use, or a statement for an uncovered key is refused. No routing function reads a lookup table: a placement by lookup table maps to session pins or to database-level or table-level mappings instead. Procedures: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-scaleout-tables.html>

## Reference tables

A table replicated to every member cluster for local joins isn't supported: routing reaches only the one mapped copy. For a small, read-mostly table that everything joins, the user can read it separately, cache or denormalize it, or keep a copy on each member cluster, reach each copy through a pinned session or a direct connection, and keep the copies the same from the application.

## Headroom

**Constraints:**
- The user sizes the member clusters as for any Aurora MySQL cluster. AWS manages and scales the routing layer, so headroom is planned for member clusters only.
- Size each member cluster so that a collocation can move onto it. One move runs as a single task, and its rate doesn't rise with member cluster size, so plan each move's time from the size of the collocation it carries.
- Routed reads run on the writer. Reads that used Aurora Replicas load the writer once routed, unless they stay on direct reader connections.
- An even spread of rows doesn't guarantee an even spread of load. After loading data, compare the member clusters' metrics and separate data skew from query skew before moving anything.
- The documentation doesn't say how many collocations each member cluster should hold. You MUST NOT state a number.

Detail: Planning collocations and headroom, <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-collocation-planning.html>
