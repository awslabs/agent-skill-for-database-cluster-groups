# Monitoring a database cluster group

A database cluster group is monitored at three levels: the group, the routing layer (when routing is on) and data movement. Monitoring works with routing turned on or off. Each member cluster stays a standard Aurora DB cluster, with its own metrics, logs, Performance Insights data and events: monitor it as any Aurora DB cluster (<https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/MonitoringAurora.html>). Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-monitoring.html>

Every read on this page is read-only. A change to what the group records or publishes is Tier 2 ([safety-tiers.md](safety-tiers.md)): a routing endpoint parameter (`modify-db-cluster-group --routing-endpoint-configuration`), a member cluster's log export or parameter group, an event subscription or a CloudWatch alarm. Show the command, state its impact and confirm before you run it. Show SQL as the [Execution guardrails](../SKILL.md#execution-guardrails) say.

## Where to look first

| Question | Where to read it |
|---|---|
| Is a metric high for the group, and which member cluster drives it? | The group's metrics under `DbClusterGroupId`, the routing layer metrics and each member cluster's metrics ([CloudWatch metrics](#cloudwatch-metrics)) |
| What happened to a statement or a connection? | The routing layer's logs and each member cluster's log groups ([Logs](#logs)) |
| Which statements carry the load? | Performance Insights or Database Insights on each DB instance of each member cluster |
| What is a session doing now? | `dbclustergroup_sys.router_processlist` and each member cluster's own views ([Routed sessions](#routed-sessions)) |
| What changed, and who changed it? | RDS events ([Events](#events)) and the audit logs |

## CloudWatch metrics

Group and routing layer metrics are in the `AWS/RDS` namespace. Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-metrics.html>

| Dimension | Filters for |
|---|---|
| `DbClusterGroupId` | One group: the group's metrics and the routing layer's metrics |
| `DbClusterGroupId`, `HostType` = `router` | The routing layer's metrics for one group only |
| `DBClusterIdentifier` | One member cluster, as for any Aurora DB cluster |

No dimension combines `DbClusterGroupId` with `DBClusterIdentifier`.

**Group metrics.** The group's metrics are under `DbClusterGroupId`, whose value is the group's identifier. To find the member cluster behind a group reading, read the same metric for each member cluster's `DBClusterIdentifier`, or for its DB instances' `DBInstanceIdentifier`. Before you act on a group reading, list the member clusters with `describe-db-cluster-groups` and check each one's status with `describe-db-clusters`.

**Member cluster metrics.** Each member cluster keeps publishing its Aurora metrics under its own `DBClusterIdentifier`. Joining a group renames no metric and changes no dimension, so existing alarms and dashboards keep working. Performance Insights and Database Insights have no group view: read them per DB instance. The routing layer doesn't report to Performance Insights.

**Side by side.** Take the same metric, period and statistic for each member cluster, one column each, and use each member cluster's DB cluster identifier with the AWS CLI and CloudWatch (its alias only in SQL at the routing endpoint).
- Don't average percentiles across member clusters: neither their average nor their maximum p99 is the group's p99.
- Separate routed sessions from direct ones: a batch job connected directly to one member cluster raises its load without routed traffic.
- For Aurora Serverless v2 member clusters, compare the minimum and maximum capacity settings, not the current capacity.

For SQL diagnostics on each member cluster, show the user a direct connection with a read-only session and a time limit. To count sessions there, use `Threads_connected`, or count by connection source ([Global connection ID](#tracing)).

```sql
-- Run on: each member cluster (direct). Shown for the user to run.
SET SESSION transaction_read_only = ON, max_execution_time = 60000, lock_wait_timeout = 5, innodb_lock_wait_timeout = 5;
```

**Data movement** publishes no CloudWatch metrics. Read `dbclustergroup_data_movement.move_info` ([data-moves.md](data-moves.md#4-monitor-the-job)), the [data movement log](#logs) and the [data movement events](#events). A job uses I/O on its source and target member clusters, so watch their metrics while it runs.

### Routing layer metrics

The routing layer publishes its metrics in `AWS/RDS` under `DbClusterGroupId`, and again with `HostType` set to `router`, only while routing is on. Each router publishes its own data points, and no dimension names one router. Full list, units and statistics: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-metrics-reference.html>

| Kind | Metrics | Unit | Statistic |
|---|---|---|---|
| Throughput (per-second count) | `RouterQueryThroughput`, `RouterSelectThroughput`, `RouterInsertThroughput`, `RouterUpdateThroughput`, `RouterDeleteThroughput`, `RouterDMLThroughput` | Count | `Sum`. Per second for the group: `Sum` over one minute, divided by 60 |
| Latency (round trip at the routing endpoint) | `RouterQueryLatency`, `RouterSelectLatency`, `RouterInsertLatency`, `RouterUpdateLatency`, `RouterDeleteLatency`, `RouterDMLLatency` | Milliseconds, with fractions | p50, p90, p99, `Average`, `Maximum` |
| Routing layer time | `RouterProcessingLatency` | Microseconds | p50, p90, p99, `Average`, `Maximum` |
| Connection levels | `RouterClientConnections`, `RouterToMemberConnections`, `ActiveRouterToMemberConnections`, `RouterPinnedConnections` | Count | `Average` (one router's mean), `Maximum` (the busiest router). Never `Sum`: no statistic gives the group total |
| Connection events | `RouterConnectionAttempts`, `RouterAbortedClients` | Count | `Sum` |
| Sign-in time | `RouterConnectionHandshakeLatency` (TLS and authentication) | Microseconds | p50, p90, p99, `Average`, `Maximum` |
| Errors | `RouterQueryRoutingErrors` (statements it couldn't route or parse), `RouterLoginFailures` | Count | `Sum` |

`RouterProcessingLatency` is the time the routing layer adds to each statement, not counting network latency. When application latency rises, compare it with the member cluster's own latency metrics to see where the time goes.

Connections count at three points, and the routing layer multiplexes them, so they don't map one to one:
1. Client connections to the routing endpoint: `RouterClientConnections`.
2. The routing layer's connections to the member clusters: `RouterToMemberConnections`. Of these, `ActiveRouterToMemberConnections` wait for a reply, and `RouterPinnedConnections` are pinned to a client session.
3. Connections on a member cluster, routed and direct, limited by its `max_connections`. Its `DatabaseConnections` includes the sessions that the routing layer and data movement jobs open on it.

### VPC endpoint metrics

The interface VPC endpoints that serve the routing endpoint publish metrics in the `AWS/PrivateLinkEndpoints` namespace, in your account: `ActiveConnections`, `NewConnections`, `BytesProcessed`, `PacketsDropped` and `RstPacketsReceived`.

**Constraints:**
- You MUST query them with all four dimensions: `Endpoint Type`, `Service Name`, `VPC Endpoint Id` and `VPC Id`. A query that names only `VPC Endpoint Id` returns no data.
- New connections per second are the per-minute `Sum` of `NewConnections` divided by 60. The most connections held in a minute are the `Maximum` of `ActiveConnections`.
- To find the endpoints, read the routing endpoint's VPC from the group, then filter the VPC console's **Endpoints** by that `VpcId` (Network access page, "Finding the routing endpoint's Amazon VPC endpoints": <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-network.html>).

```bash
# Runs at: AWS CLI. Read-only.
aws rds describe-db-cluster-groups --region <region> --db-cluster-group-identifier <group> \
  --query 'DBClusterGroups[0].RoutingEndpointConfigurationInfo.{VpcId:VpcId,Subnets:VpcSubnetIds,SecurityGroups:VpcSecurityGroupIds,Endpoint:Endpoint}'
```

### Client-side checks

Record latency and errors per statement type in the application. Add scheduled checks that separate the routing path from each member cluster:
1. A `SELECT 1` at the routing endpoint, which the routing layer answers itself. It checks the routing path only.
2. A routed read for each member cluster: a read of one row of a table mapped to it, at the routing endpoint.
3. A direct read for each member cluster, on its own endpoint.

Run all three: `SELECT 1` alone doesn't reach any member cluster. The `SELECT 1` check is not a pool health check: a pool checks a connection with a statement on a mapped table ([query-support.md](query-support.md)).

## Routed sessions

`dbclustergroup_sys.router_processlist` lists the sessions that came through the routing layer and the member cluster each one runs on. Direct connections appear only on their member cluster. Read it at the routing endpoint in an unpinned session. Reading other router users' sessions needs `dbclustergroup_process_admin` ([getting-started.md](getting-started.md)). Its `WHERE` clause takes comparisons of a column with a literal (`=`, `!=`, `<>`, `<`, `<=`, `>`, `>=`) joined by `AND`, and `LIMIT n`, `LIMIT n OFFSET m` or `LIMIT m, n`. It refuses `OR`, `NULL` comparisons, `IS NULL`, `LIKE`, `IN`, `ORDER BY`, `GROUP BY`, `DISTINCT` and joins ([System tables](glossary.md#system-tables)). For other filters, read the whole table and filter in your client:

```sql
-- Run on: routing endpoint. Read-only.
SELECT id, user, host, db, command, time FROM dbclustergroup_sys.router_processlist WHERE user = '<router_user>';
-- Run on: routing endpoint. Read-only. Statements that have run for a minute or more.
SELECT id, user, db, command, time FROM dbclustergroup_sys.router_processlist WHERE command = 'Query' AND time >= 60;
```

`SHOW PROCESSLIST` at the routing endpoint returns `ERROR 1235` unless the session is pinned. In a pinned session the process list is the member cluster's own. A thread ID is local to one member cluster, so read the process list again after every change of pin.

## Logs

Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-logging.html>

**Routing layer logs.** The routing layer writes an error log, an audit log and a slow query log to CloudWatch Logs in your account, one log stream per routing layer task.
- The error log is always written. It records failed sign-ins, locked accounts, expired passwords and connections that end during sign-in, not sessions that end after sign-in.
- The routing endpoint parameter `enable_cloudwatch_logs_exports` turns on the audit log, the slow query log or both (`audit`, `slowquery`, `audit,slowquery`). Its default is empty, so both are off. It is not the `--enable-cloudwatch-logs-exports` option of `modify-db-cluster`, which sets one member cluster's logs, and neither changes the other.
- `server_audit_events` (default `CONNECT,QUERY`), `server_audit_incl_users` and `server_audit_excl_users` select what the audit log records. `long_query_time` (default 10 seconds) is the slow query threshold.
- The log groups are `/aws/rds/cluster-group/<group-identifier>/error`, `/audit` and `/slowquery`. They exist before the routing layer starts, and the service sets no retention on them.
- A pinned session's statements aren't in the slow query log, and aren't in the audit log except the statement that sets the first pin: read the member cluster's logs for those.

On a modify, only the parameters you name change, and the others keep their values. The routing layer applies the change asynchronously, and the API doesn't report when. To turn on the audit and slow query logs, state the impact first: the routing layer starts publishing those logs to their log groups, which have no retention set, and no member cluster's logs change. Verify that new entries reach `/audit` and `/slowquery`.

```bash
# Runs at: AWS CLI. Tier 2: changes the routing layer logs. Run only after you confirm.
aws rds modify-db-cluster-group --region <region> --db-cluster-group-identifier <group> \
  --routing-endpoint-configuration '{"Parameters":{"enable_cloudwatch_logs_exports":"audit,slowquery"}}'
```

**Reading them.** The error log uses the Aurora MySQL error log format, with the subsystem `Router`. The slow query log uses the Aurora MySQL slow query log format: the query time is measured at the routing layer, and the lock time and row counts come from the member cluster. The audit log uses the Advanced Auditing format, with the group's identifier as the server host, and writes no `TABLE` events. It arrives after a short delay. Statements in both logs start with the trace comment and are cut at 64 KiB (ending in `[Truncated...]`). For a complete record of the statements that ran, use the member cluster audit logs: each records routed statements (under the member cluster user with the router user's name) and direct ones. Turn on Advanced Auditing with the same `server_audit_logging`, `server_audit_events`, `server_audit_incl_users` and `server_audit_excl_users` values in every member cluster's DB cluster parameter group. To tell routed sessions from pinned-session or direct ones there, classify by `_rds_connection_source`, never by the `tid` comment or the host. The routing layer audit log also records each statement that changes a data mapping or a router user, with the router user who ran it.

**Data movement log.** Each job writes to `/aws/rds/cluster-group/<group-identifier>/data-movement`, with no retention. It records when each phase starts or resumes (`PRECHECKS`, `SEEDING`, `CDC_REPLICATION`, `CUTOVER`), whether a cutover was automatic or manual and whether it succeeded or fell back to `CDC_REPLICATION`, and the job's progress once a minute. A fatal error is one `INFO` line without the error text: read `errors` and `cleanup_status` in `move_info`.

**Member cluster logs.** Each member cluster keeps its engine's standard logs and doesn't take its log export setting from the group: set the log parameters and log export on each member cluster, with the same values on every one. A routed statement appears under the member cluster user with the router user's name, with objects under their cluster names (map them with `dbclustergroup_sys.data_mappings`). The client's connection attributes, such as `program_name`, don't reach the member cluster.

## Tracing

Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-trace-session.html>

**Trace ID.** The routing layer puts a `/* tid=<trace_id> */` comment on every statement that it sends to a member cluster. The same ID starts the statement text in its audit and slow query logs. One trace ID covers one client query. A pinned session, a statement the routing layer answers itself, and a direct connection carry none. The first 12 hexadecimal digits are the statement's creation time, in milliseconds since the Unix epoch, UTC.

To get it in the application, run `SELECT dbclustergroup_trace_id();` in the same session right after the statement to trace, once, and record the value with the result. It returns the previous statement's trace ID, or `NULL` when it had none (also for the first statement of a session). It is a function call: show it for the user to run.

To follow a statement, search its trace ID with one CloudWatch Logs Insights query over the routing layer's audit and slow query log groups and the member cluster's log groups. If you don't know the member cluster, search every member cluster's log groups: one query spans at most 50 log groups.

**Global connection ID.** Each routed session has a global connection ID, unique across the group: `SELECT CONNECTION_ID()` at the routing endpoint, or the `id` column of `router_processlist`. On a member cluster, a session that the routing layer opened carries `_rds_connection_source` = `ROUTER` and `_rds_router_connection_id` in `performance_schema.session_connect_attrs`, which needs `performance_schema` on. Show the user the lookup to run on each instance endpoint (direct), as a user with `PROCESS` and `SELECT` on `performance_schema`:

```sql
-- Run on: each instance endpoint of each member cluster (direct). Shown for the user to run.
SELECT @@hostname AS instance, t.PROCESSLIST_ID AS member_pid, t.PROCESSLIST_COMMAND AS command,
       t.PROCESSLIST_TIME AS seconds, LEFT(t.PROCESSLIST_INFO, 200) AS current_sql
FROM performance_schema.session_connect_attrs a
JOIN performance_schema.threads t ON t.PROCESSLIST_ID = a.PROCESSLIST_ID
WHERE a.ATTR_NAME = '_rds_router_connection_id' AND a.ATTR_VALUE = '<router_connection_id>';
```

A session with no such attribute is a direct connection. Filter `router_processlist` with the ID as a literal: `WHERE id = CONNECTION_ID()` is refused with `ERROR 1235`. If `performance_schema` is off (a static parameter, set in the DB parameter group, applied after a restart), match sessions by user and by the `tid` comment instead.

**From a lock wait back to the routed session.** Lock and transaction state is on the writer of the member cluster that holds the rows, and the routing layer doesn't show it.
1. List every instance endpoint of each member cluster (`describe-db-instances --filters Name=db-cluster-id,Values=<member_cluster_id>`): session views are per instance, and the cluster endpoint reaches only the writer.
2. On the writer (direct), build the blocking chain from `performance_schema.data_lock_waits`, and join each end to `_rds_router_connection_id`. For a long transaction, start from the oldest `trx_started` in `information_schema.innodb_trx`, and measure its age only from `trx_started`. Show these reads for the user to run.
3. At the routing endpoint, read each ID in `router_processlist`, one literal ID per statement. A blocker with no global connection ID is a direct connection, such as a schema tool.

Ending a session with `KILL` is a separate step, shown for the user to run ([query-support.md](query-support.md)).

## Events

Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-group-events.html>

- The source types are `db-cluster-group` for groups and `db-cluster-group-snapshot` for group snapshots.
- Under `db-cluster-group`, the group publishes events for data movement jobs (notification and failure categories) and for group upgrades (maintenance and failure): one when an upgrade starts, one when each wave starts and one when it finishes, and one when the upgrade finishes. Each member cluster also emits events when its own upgrade starts and completes.
- Creating, modifying or deleting a group, adding or removing a member cluster, and changing routing publish no group event: read their state with `describe-db-cluster-groups`.
- Each member cluster and its DB instances emit the standard Aurora events. Include each member cluster and its DB instances in your event subscriptions (<https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/USER_Events.Subscribing.html>).
- Data movement events (notification and failure) include: started, failed validation, prechecks running, passed or failed, seeding in progress, completed or failed, CDC replication in progress or failed, ready for cutover, cutover initiated, completed or failed (the job goes back to CDC replication), a rejected cutover or cancel request, and the job completed, failed, canceled or failed to cancel. A failure event means: read `errors` in `move_info` ([data-moves.md](data-moves.md#4-monitor-the-job)).
- Data movement events are best effort: `move_info` is the record of a job's state. The ready-for-cutover event comes only for a job started with `MANUAL_CUTOVER = 1`, when replication lag is at or below 5 seconds; check the lag in `move_info` before the cutover, because it can rise again.

```bash
# Runs at: AWS CLI. Read-only.
aws rds describe-events --region <region> --source-type db-cluster-group --source-identifier <group> \
  --duration <minutes> --query 'Events[].[Date,Message]' --output text
```
