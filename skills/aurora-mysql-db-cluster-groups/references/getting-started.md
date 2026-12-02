# Getting started with a database cluster group

Read this page when the user sets up a first group: creating it, adding member clusters, turning on routing, creating router users, connecting an application, and writing the first data mapping. Each step adds one capability, and the user can stop after any step. To bring clusters that already split an application's data, also read [onboard-existing-shards.md](onboard-existing-shards.md). Detail: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-getting-started.html>

## 1. Check the prerequisites

**Constraints:**
- You MUST check that the user's AWS CLI has the group operations: `aws rds describe-db-cluster-groups --region <region>` returns a `DBClusterGroups` list.
- You MUST tell the user that every member cluster must be in the group's AWS account and Region, run the group's engine on a supported engine version, and not be in an Aurora global database. The getting-started prerequisites also ask for the group's VPC, so check the current documentation. The engine is chosen at create time and can't change later.
- You MUST take the engine version from the Limitations and considerations page (<https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html>) and quote it with the link: 8.4.900 in the documentation, and the page wins. You MUST NOT use `describe-db-engine-versions` to decide it.
- For routing, the user needs subnets in at least two Availability Zones of the group's VPC, and a security group that allows inbound TCP on port 3306 (it can't be changed) from the application and the SQL host. This security group controls traffic to the routing endpoint only. Reserve two free IP addresses in those subnets.
- For routing, every member cluster SHOULD use the same engine version. Routed sessions take `sql_mode`, `time_zone`, `autocommit` and `transaction_isolation` from the routing endpoint parameters (step 2), or from the routing layer's defaults when a parameter isn't set. The routing layer also sets `auto_increment_increment` (to 1), `sql_auto_is_null` (to 0), `completion_type` (to `NO_CHAIN`), the character set and the session timeouts `wait_timeout`, `interactive_timeout` and `net_write_timeout` itself. Member cluster values for these don't apply to routed sessions. Every other variable, such as `innodb_lock_wait_timeout` or `max_execution_time`, takes each member cluster's own value unless the session sets it: keep those the same on every member cluster. The default `sql_mode` is empty, so routed writes aren't strict: tell the user to set it, for example to `STRICT_TRANS_TABLES`. `time_zone` defaults to `+00:00`. Keep other parameters that change how a statement is interpreted the same on every member cluster: the group doesn't align parameter groups.
- The user runs SQL from a host inside the VPC with a MySQL client.

## 2. Create the group

`create-db-cluster-group` is Tier 2 ([Safety guardrails](../SKILL.md#safety-guardrails)). Before you ask for confirmation, state these impacts:
- It creates a new group resource. The group has automated backups from creation, they can't be turned off, and the shortest retention period is one day.
- The engine can't change later.
- It counts toward the account's group quota ([Quotas and limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html#databaseclustergroups-limitations-quotas)).
- With `--enable-routing`, it also creates the routing layer, one routing endpoint and the first administrative router user, which holds `dbclustergroup_super_admin`. While routing is on, the routing endpoint's subnets, security groups and network type can't change.
- Routing on sends no connection through the routing layer. Applications keep their direct connections until the user points them at the routing endpoint.

```bash
# Runs: AWS CLI. Creates a group without routing (the agent runs this after Tier 2 confirmation).
aws rds create-db-cluster-group --region <region> \
  --db-cluster-group-identifier <group_id> \
  --engine aurora-mysql \
  --backup-retention-period <days> \
  --preferred-backup-window <hh24:mi-hh24:mi> \
  --preferred-maintenance-window <ddd:hh24:mi-ddd:hh24:mi>
```

To create the group with routing on, the call also takes `--enable-routing`, `--admin-username <admin_user>`, `--routing-endpoint-configuration '{"VpcSubnetIds":["<subnet_1>","<subnet_2>"],"VpcSecurityGroupIds":["<sg>"],"NetworkType":"IPV4"}'` and the administrator password in `--cli-input-json file://<password_file>`.

**Constraints:**
- A create with routing on carries the router administrator password. You MUST NOT create, read or write that password file. Show the full command, and tell the user to run it themselves with a JSON file that only they can read (`{"AdminUserPassword": "<password>"}`, mode 600), and to delete the file afterwards.
- `--routing-endpoint-configuration` without `--enable-routing` fails with `InvalidParameterCombination`. Left out, `VpcSecurityGroupIds` and `NetworkType` default to the VPC's default security group and `IPV4`.
- Routing endpoint parameters go in a `Parameters` map in `--routing-endpoint-configuration`, for example `"Parameters":{"sql_mode":"STRICT_TRANS_TABLES"}`. Changing them later is a `modify-db-cluster-group` call (Tier 2).
- The map accepts only `autocommit`, `sql_mode` (any SQL modes except `NO_BACKSLASH_ESCAPES`), `time_zone` (a named zone or an offset, not `SYSTEM`), `transaction_isolation`, `enable_cloudwatch_logs_exports`, `long_query_time`, `server_audit_events`, `server_audit_incl_users` and `server_audit_excl_users`. A request with any other name, or a value outside the valid values, fails and changes nothing. List: <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-group-lifecycle.html#databaseclustergroups-group-lifecycle-engines>
- **Verify:** repeat `describe-db-cluster-groups --db-cluster-group-identifier <group_id>` at an interval the user agrees to, until `Status` is `available`. With routing, check `RoutingEnabled` is `true` and copy the routing endpoint from `RoutingEndpointConfigurationInfo.Endpoint`. You MUST NOT compose the endpoint name yourself.
- **Undo:** deleting the group is Tier 3. Refuse it and follow the Tier 3 response.

## 3. Add the member clusters

Add each cluster with `add-db-cluster-to-db-cluster-group`. A group has at most 20 member clusters by default, and AWS Support can raise the quota to 1,000 ([Quotas and limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html#databaseclustergroups-limitations-quotas)). Add one cluster at a time, and check each member cluster before the next add. On the preview engine version (8.4.900 in the documentation), a cluster joins with no DB instances, so the add restarts nothing and drops no connections. Follow the Tier 2 entry in [Safety guardrails](../SKILL.md#safety-guardrails): it lists the checks before each add and the verification. Adding a cluster copies no data and doesn't change its endpoints.

```bash
# Runs: AWS CLI. One cluster per call (the agent runs this after Tier 2 confirmation).
aws rds add-db-cluster-to-db-cluster-group --region <region> \
  --db-cluster-group-identifier <group_id> \
  --db-cluster-identifier <cluster_id> \
  --db-cluster-group-upgrade-wave <wave>
```

**Constraints:**
- Before each add, run `describe-db-clusters` for the cluster and check its engine, engine version, account and Region, that it isn't in an Aurora global database or another group, that its backup retention period is at least the group's, and that its preferred maintenance window doesn't overlap the group's backup window. Also check that it is `available` or `creating`, that it isn't an Aurora Limitless Database cluster and has no data groups, that an Aurora Serverless v2 minimum capacity is above 0 ACUs, that no instance uses a `db.t*` class, and that its Availability Zones are in the group's zone group. An add can fail if a check doesn't hold, for example with `InvalidParameterValue` for an engine version below the group's minimum.
- On the preview engine version, a DB cluster has DB instances only while it is in a group. To bring in a new cluster, create it without DB instances, add it, then create its instances (`create-db-instance`, Tier 1) once it has joined. A `create-db-instance` call before the cluster joins fails with `InvalidDBClusterStateFault`.
- An existing cluster can't be upgraded to the preview engine version. Restore a snapshot of it onto that version (from an earlier 8.4 version only, not from Aurora MySQL version 3) and add the restored cluster. It is a new DB cluster with its own endpoints, and writes made after the snapshot don't reach it.
- **Verify:** `describe-db-cluster-groups --db-cluster-group-identifier <group_id> --query 'DBClusterGroups[0].DBClusterGroupMembers'` lists the cluster. The add is complete when the cluster is `available` in `describe-db-clusters` and, with routing, its alias appears in `dbclustergroup_sys.member_cluster_mappings`. A pin to the alias must also answer before you map anything to it.
- **Undo:** remove the cluster with `remove-db-cluster-from-db-cluster-group`, a Tier 2 change with its own checks.

## 4. Turn on routing later

If the group was created without routing, routing is turned on with `modify-db-cluster-group --enable-routing`, with the same `--admin-username`, `--routing-endpoint-configuration` and password file as a create. Turning routing on or off is Tier 3: refuse it and give the Tier 3 response ([Safety guardrails](../SKILL.md#safety-guardrails)). You MAY describe the group and list its member clusters to help the user plan the change for their change-control process.

## 5. Create router users

Every login at the routing endpoint uses two accounts with the same name: a router user at the routing endpoint, which the routing layer authenticates, and a member cluster user on every member cluster the login must reach, which that member cluster checks data privileges against. The group copies no users or roles. The member clusters' own admin user doesn't sign in at the routing endpoint.

Show these statements for the user to run. Users and grants are Tier 2 DDL: state the impact (who gains which access, on which member clusters), then confirm.

```sql
-- 1. Run on: each member cluster, through its own cluster endpoint, as a user that can create users.
--    Create it on every member cluster first. Routed sessions don't use this password.
CREATE USER IF NOT EXISTS '<app_user>'@'%' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT, INSERT, UPDATE, DELETE ON <cluster_db>.* TO '<app_user>'@'%';

-- 2. Run on: routing endpoint, as a router user with dbclustergroup_user_admin.
--    Use the narrowest host part the clients need (an IP address or range; host names aren't resolved).
CREATE USER '<app_user>'@'<host>' IDENTIFIED BY '<password>';
```

**Constraints:**
- Grant data privileges on the member clusters, never at the routing endpoint. The routing endpoint refuses a data privilege `GRANT` with `ERROR 1227 ... unknown privilege`, `SET ROLE` with `ERROR 1235` and `SET DEFAULT ROLE` with `ERROR 1064`. Each member cluster matches the member cluster user's host part against the client IP address, which the routing layer forwards. Host `%` matches every client. A narrower host part matches only clients in its range.
- Before you create a router user, check which member clusters already have a user of that name: the router user gets all of that user's data privileges there.
- Grant routing layer privileges at the routing endpoint with global scope, only as needed: `GRANT dbclustergroup_metadata_admin ON *.* TO '<user>'@'<host>';`. You MUST NOT suggest `GRANT ALL ON *.*`: it grants every routing layer privilege except `dbclustergroup_super_admin`, including `dbclustergroup_user_admin`.
- To grant or revoke a routing layer privilege, the granting router user needs that privilege `WITH GRANT OPTION`, or `dbclustergroup_super_admin` `WITH GRANT OPTION`: `dbclustergroup_user_admin` alone grants nothing. Revoke with `REVOKE <privilege> ON *.* FROM '<user>'@'<host>';`. To change another router user's password, a user needs `dbclustergroup_user_admin` and the grant option on every routing layer privilege the target holds, or the statement fails with `ERROR 1227`. A router user can always change its own password.

| Privilege | Allows |
|---|---|
| `dbclustergroup_super_admin` | Everything below |
| `dbclustergroup_user_admin` | Create, change and drop router users |
| `dbclustergroup_metadata_admin` | Data mapping writes, scaleout tables, routing functions |
| `dbclustergroup_move_admin` | Data moves |
| `dbclustergroup_metadata_read_only` | Read `data_mappings`, `member_cluster_mappings` and `move_info`, with no writes. Use it for a read-only option-file user |
| `dbclustergroup_process_admin` | Read other users' sessions in `router_processlist` |
| `dbclustergroup_connection_admin` | End other users' sessions or queries |

- Run user and grant statements outside a transaction. Inside one, the routing layer refuses them with `ERROR 1179`.
- Router users sign in with a password (`caching_sha2_password`, or `mysql_native_password` for older clients). IAM database authentication isn't available at the routing endpoint. You MUST NOT show a router `CREATE USER ... IDENTIFIED WITH AWSAuthenticationPlugin` statement or a `GRANT rds_iam` at the routing endpoint. To use IAM database authentication, connect to a member cluster directly, with IAM database authentication turned on for that cluster. The IAM policy for that connection is the same as for any Aurora DB cluster ([IAM database authentication](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/UsingWithRDS.IAMDBAuth.html)).
- **Verify:** sign in at the routing endpoint as the new user and read one row from each mapped database. A missing member cluster user or grant shows up on the first statement routed there, not at sign-in.
- **Undo:** drop the user at the routing endpoint and on every member cluster. Dropping one side only leaves a working login on the other. Dropping a router user doesn't end its open sessions: lock it, end them with `KILL CONNECTION`, then drop it.

## 6. Connect an application

| Connect to | Use it for | Names |
|---|---|---|
| Routing endpoint, unpinned (query routing mode, the default) | Application reads and writes on mapped data; mapping and scaleout changes | Router names from the data mappings |
| Routing endpoint, pinned to one member cluster | DDL, admin statements, catalog reads, temporary tables, locks and XA on one member cluster | Cluster names on that member cluster |
| A member cluster's own endpoints | Applications kept on one member cluster, replica reads, bulk loads, schema tools, monitoring | Cluster names |

```bash
# Run on: SQL host or application host. The option file holds the router user name and password.
mysql --defaults-extra-file=<option_file> -h <routing_endpoint> -P 3306 \
  --ssl-mode=REQUIRED --default-character-set=utf8mb4
```

**Constraints:**
- The routing endpoint requires TLS 1.2 or 1.3 and refuses a connection without TLS (`ERROR 3159`). It accepts only a utf8mb4 handshake and refuses other client character sets with `ERROR 1115`. Set both in the driver too. The routing endpoint presents a public certificate from AWS Certificate Manager: to verify it, use a trust store that has the Amazon Trust Services root certificates, and check that the host name matches the routing endpoint. The RDS certificate bundle doesn't verify it.
- The routing endpoint is reachable from the VPC and connected networks only. Read its name from `describe-db-cluster-groups`.
- A direct connection to a member cluster doesn't go through the routing layer, so routing layer privileges and router user host parts don't apply to it: the member cluster authenticates and authorizes it. When applications use the routing endpoint, allow direct connections only from the hosts that need them, such as the change pipeline and administrator hosts.
- Credentials come from a MySQL option file, AWS Secrets Manager or the credential chain (**Credential safety** in [Global rules](../SKILL.md#global-rules)). At the routing endpoint, the router user signs in with a password: IAM database authentication isn't available there.
- Routed statements run on each member cluster's writer. For replica reads, connect directly to the member cluster's reader endpoint. The group has one routing endpoint, for read-write traffic. You MUST NOT recommend the `ReaderEndpoint` value that `describe-db-cluster-groups` returns as a way to keep writes off the writers: it reaches the writers and accepts writes.
- Driver settings: turn on autocommit in a session that writes mappings. For a scaleout table, server-side and text prepared statements both route by the routing key value of each execute. Bind the routing key as its native type. Outside a pin, the routing layer refuses server-side cursors and long data ([query-support.md](query-support.md#drivers-orms-and-tools)). Turn off protocol compression. Send one statement per request. For suggested versions and settings, link the AWS documentation page "Drivers, ORMs, and tools".
- The routing layer closes a connection 30 minutes after its last statement or `COM_PING` (TCP keepalive doesn't count), and ends every connection 12 hours after it opened. Set pool idle timeouts below 30 minutes and maximum lifetimes below 12 hours, with jitter.
- **Pinning.** `SET SESSION router_cluster_pin = '<member_cluster_alias>';` (optionally `'<alias>@<cluster_db>'`) pins, and `SET SESSION router_cluster_pin = DEFAULT;` unpins. Pin and unpin outside a transaction. A pin lasts until unpin or the end of the session, uses cluster names, can't reach the group's system tables or a scaleout table by name, and doesn't follow a mapping change or a move. Keep pins out of pooled application connections, and clear a pin before a connection goes back to a pool. A write through a pin bypasses routing: keep each row of a scaleout table's member table on the member cluster its routing key maps to, or the routing layer can't read the row by its key.
- Any router user can pin. A pin to a member cluster where the router user has no same-named member cluster user fails.

## 7. Write the first mapping and verify it

Create the database on its member cluster first, over a direct connection: the routing layer creates no objects and doesn't check that they exist. Then write one database-level mapping with its own collocation. The statement, the checklist and the export steps are in [data-mappings.md](data-mappings.md): follow it for every mapping write.

**Verify:**
1. Read the mapping back at the routing endpoint: `SELECT * FROM dbclustergroup_sys.data_mappings;`.
2. From a new connection, as the application's router user, read one row of a mapped table: `SELECT * FROM <db>.<table> LIMIT 1;`.

`SELECT 1` and system-table reads prove only the sign-in and the routing path, because the routing layer answers them itself ([scheduled checks](monitoring.md#client-side-checks)). A `USE` of an unmapped name succeeds, and its error arrives with the first query.
