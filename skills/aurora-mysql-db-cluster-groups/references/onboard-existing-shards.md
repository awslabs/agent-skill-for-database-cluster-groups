# Onboarding existing shards into a database cluster group

Read this page when an application already splits its data across several Aurora MySQL clusters (by a directory in the application, or by a proxy) and the user wants to manage them as a group and describe the split with data mappings. For a first group from scratch, read [getting-started.md](getting-started.md). Detail: "Describing existing data partitions with data mappings", under Sending traffic through the routing layer: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-routing-traffic.html>.

An existing cluster can't be upgraded to the preview engine version, so each one joins as a copy restored from its snapshot. The restored cluster is a new DB cluster with its own endpoints. Writes made after the snapshot don't reach it. The directory or the proxy keeps working against the original clusters until the user points it at the member clusters. The user routes applications one at a time.

## 1. Check each cluster before it joins

**Constraints:**
- Each cluster MUST be an Aurora MySQL 8.4 cluster in the group's account and Region, in one zone group of the Region, not in an Aurora global database and not in another group. Its restored copy runs the preview engine version (link the requirements page, never a version from memory). An Aurora MySQL version 3 snapshot can't be restored onto it. A backend of another engine or another MySQL-compatible database can't join as it is: link the Aurora migration documentation instead.
- Check the maintenance window (no overlap with the group's backup window), the backup retention period (at least the group's) and, for Aurora Serverless v2, a minimum capacity above 0 ACUs.
- On each cluster, over a direct connection, list the triggers, routines, events, views and foreign keys of each database, and check that none uses a database that will live on another member cluster. Such objects fail once the databases are on different member clusters: keep those databases in one collocation, or change the object first.

```sql
-- Run on: each cluster, through its own cluster endpoint. Read-only.
SELECT TRIGGER_NAME, EVENT_OBJECT_TABLE FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = '<cluster_db>';
SELECT ROUTINE_TYPE, ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = '<cluster_db>';
SELECT EVENT_NAME, STATUS FROM information_schema.EVENTS WHERE EVENT_SCHEMA = '<cluster_db>';
SELECT VIEW_NAME, TABLE_SCHEMA, TABLE_NAME FROM information_schema.VIEW_TABLE_USAGE WHERE VIEW_SCHEMA = '<cluster_db>';
SELECT TABLE_NAME, CONSTRAINT_NAME, REFERENCED_TABLE_SCHEMA FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = '<cluster_db>' AND REFERENCED_TABLE_SCHEMA <> TABLE_SCHEMA;
```

- If the user plans data moves later, the clusters MUST meet the binary log settings a move needs, such as `binlog_format = ROW` and `binlog_row_image = FULL` ([data-moves.md](data-moves.md#1-check-the-preconditions)).

## 2. Add the clusters, one at a time

Create the group first if it doesn't exist ([getting-started.md](getting-started.md#2-create-the-group)). For each cluster, take a snapshot and restore it onto the preview engine version (8.4.900 in the documentation) with `restore-db-cluster-from-snapshot`. Then add each restored cluster with `add-db-cluster-to-db-cluster-group`, a Tier 2 change. Follow its entry in [Safety guardrails](../SKILL.md#safety-guardrails). The add restarts nothing. Stop writes to the original cluster, or copy them over, before traffic switches.

**Verify each add before the next one:**
1. `describe-db-cluster-groups` lists the cluster in `DBClusterGroupMembers`. Then create its writer, and its readers if it needs them.
2. With routing on, `dbclustergroup_sys.member_cluster_mappings` lists its alias, and a pin to it answers:

```sql
-- Run on: routing endpoint, outside a transaction, in a separate session.
SET SESSION router_cluster_pin = '<member_cluster_alias>';
SELECT @@aurora_version;
SET SESSION router_cluster_pin = DEFAULT;
```

Write no mapping that names the cluster until both checks pass. After step 2 the group gives upgrades in waves, group backup and restore, and monitoring. Applications reach the member clusters at the restored clusters' new endpoints. If the user doesn't need routing, stop here.

## 3. Prepare routing

1. Routing must be on. Turning it on for an existing group is Tier 3 ([getting-started.md](getting-started.md#4-turn-on-routing-later)).
2. For each application database user, create the member cluster user on every member cluster and the router user at the routing endpoint ([getting-started.md](getting-started.md#5-create-router-users)).
3. Run a compatibility pass on an Aurora clone of a cluster, in a group used for testing, never in the production group. Check the statements the application sends against [query-support.md](query-support.md), where its DDL runs, that its driver connects over TLS with utf8mb4, pool lifetimes and sizes, and reads that use reader endpoints today. Routed sessions take `sql_mode`, `time_zone`, `autocommit` and `transaction_isolation` from the routing endpoint parameters, not the cluster's parameter group: check the application with those values. Keep an application on its direct connection while a critical path is refused.

## 4. Describe the existing split with mappings

Mappings describe where the data already is, so no data moves. Every mapping write follows [data-mappings.md](data-mappings.md): export first, one checked write at a time, outside a transaction, and read the mappings back after each statement. A load that spans several statements can stop part way.

| Existing layout | Mappings |
|---|---|
| One database per tenant, a directory says which cluster | One database-level mapping per tenant database, each in its own collocation, so each tenant can move on its own later |
| The same database name on every cluster (for example `app` on three clusters) | One database-level mapping per copy, with a unique router name each (`app_s1`, `app_s2`, `app_s3`), each in its own collocation |
| The same table name on every cluster | One table-level mapping per copy, with a unique router name each (`app.orders_m1`, `app.orders_m2`, `app.orders_m3`), each in its own collocation |
| A proxy rule that sends a database or one table to a backend | A database-level or table-level mapping |
| Placement by a lookup table | Mappings that record the lookup's placement, or a session pin to the member cluster that holds the key |
| Tables split by a key with modulo, prefix or key-range placement | A scaleout table over the existing tables with a `MOD`, `PREFIX` or `COLUMN` routing function, if it selects the same cluster for every key ([section 6](#6-later-replace-the-directory-or-proxy-placement)) |

Some proxy features have no group equivalent. Tell the user to change the application for these before routing it:

| Proxy feature | Instead |
|---|---|
| Lookup by a column other than the split key | Read an index table first, then read by key |
| Scatter queries, joins or transactions across clusters | One statement per member cluster, merged in the application |
| Reference tables copied to every cluster | Cache or denormalize them, or keep them in their own database |
| Read/write splitting to replicas | Direct connections to the member cluster's reader endpoint |
| Proxy-managed sequences | Values generated in the application. An `AUTO_INCREMENT` column counts within one member cluster, so its values can repeat between member clusters |

With unique router names, the application keeps its directory and changes only the endpoint and the name it uses.

## 5. Cut over one application at a time

**Constraints:**
- You MUST tell the user to rehearse the cutover and the point-back on a group used for testing, and to write a checklist: per step, the application or directory entry it routes, the check that confirms it, the go/no-go condition and the exact setting to change back.
- Before any traffic moves, verify through the routing endpoint while every request still uses its direct connection: one routed read per mapping, compared with the same read on the member cluster's own endpoint (for example one tenant's row counts read both ways).
- Route in this order, per application or per directory entry, never per statement:
  1. Retry-safe work: reports, read-only jobs, idempotent queue consumers.
  2. Reads, one application instance at a time. Routed reads run on the writer, so check writer headroom or keep replica reads on direct connections.
  3. Writes, after the reads are verified.
- Hold each step for an observation window. Continue only when a routed read per member cluster returns the expected rows, the error rate is at baseline and the logs show no refused statement.
- The application MUST retry `ERROR 1412` (a statement routed on an older mapping) and rerun the whole transaction after `ERROR 63928` before it is routed.

## Point back and roll back

To go back at any step, change the application's connection setting or directory entry back to the member cluster endpoint. Nothing needs copying: the routing layer reaches the same data, so routed writes are already on the member cluster. If a move has run since, going back means moving the collocation back ([data-moves.md](data-moves.md)). After a table becomes a scaleout table, merging its member tables back is a copy that the user runs.

To stop routing a workload, point it at the member cluster endpoints with cluster names, export the mappings, then delete the mappings it no longer uses, each a Tier 2 write ([data-mappings.md](data-mappings.md)). The member clusters stay in the group.

## 6. Later: replace the directory or proxy placement

This is a separate, later step. If `MOD` on the existing key selects the same cluster as today, the existing tables can become the member tables of a scaleout table and the data stays where it is. `HASH` uses the routing layer's own hash, so it doesn't reproduce a hash that a proxy computes. Otherwise, the tables are converted to new member tables and backfilled. Read [design.md](design.md) for the routing key rules first: the key must be on every table a tenant owns, non-nullable, of one type, and part of every unique constraint.
