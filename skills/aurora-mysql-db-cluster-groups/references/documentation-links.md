# Documentation links for database cluster groups for Aurora

## Overview

- Database cluster groups for Aurora: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups.html
- Getting started with database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-getting-started.html

## Concepts

- Overview of database cluster groups for Aurora: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-what-is.html
- Architecture of a database cluster group: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-architecture.html
- Data mappings and collocations: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-mappings.html
- Scaleout tables and routing functions: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-scaleout-tables.html
- Sending traffic through the routing layer: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-routing-traffic.html
- Sessions, transactions, and session pinning: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-sessions.html

## Setting up and creating

- Network access: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-network.html
- Limitations and considerations for database cluster groups (engine version, prerequisites, quotas): https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html
- Creating, modifying, and deleting a database cluster group: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-group-lifecycle.html
- Routing endpoint parameters: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-group-lifecycle.html#databaseclustergroups-group-lifecycle-engines
- Connecting to the routing endpoint: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-connecting.html
- Drivers, ORMs, and tools: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-drivers-orms.html

## Working with data

- Managing data placement: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-placement.html
- Using database-level and table-level mappings: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-mapping-levels.html
- Loading data into member clusters: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-loading-data.html
- Running queries and transactions through the routing layer: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-queries.html
- Changing data mappings: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-changing-mappings.html
- Changing a routing function: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-changing-routing-function.html

## Managing

- Managing a database cluster group: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-managing.html
- Moving data between member clusters: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-data-movement.html
- Planning collocations and headroom: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-collocation-planning.html
- Troubleshooting an unreachable member cluster or a stall: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-ts-stalls.html
- Backing up and restoring a database cluster group: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-backups.html
- Upgrading a database cluster group in waves: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-upgrades.html
- Adding and removing member clusters: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-member-clusters.html

## Monitoring

[monitoring.md](monitoring.md) summarizes metrics, logs, events and tracing from these pages. Monitor each member cluster as any Aurora DB cluster.

- Monitoring database cluster groups for Aurora: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-monitoring.html
- CloudWatch metrics for database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-metrics.html
- Routing layer metrics reference for database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-metrics-reference.html
- Logs for database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-logging.html
- Amazon RDS events for database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-group-events.html
- Tracing a session or statement across the group: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-trace-session.html
- Monitoring metrics in an Amazon Aurora cluster (each member cluster): https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/MonitoringAurora.html

## Reference and security

- Availability and pricing (Regions), in the overview: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-what-is.html#databaseclustergroups-wi-availability-and-pricing
- Quotas for database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-limitations.html#databaseclustergroups-limitations-quotas
- Troubleshooting database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-troubleshooting.html
- IAM and API permissions: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-iam.html
- Security in database cluster groups: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-security.html
- Router users and routing layer privileges: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-router-users.html
- Maintaining router users: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-maintaining-router-users.html
- Encryption in transit (TLS) and at rest: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/databaseclustergroups-tls.html

## Values the documentation doesn't publish

Say that a value is not published only for these. For any other point, link the page that covers it.

- The copy rate of a data movement job. The rate of one move doesn't rise with member cluster size: plan its time from the size of the collocation (Planning collocations and headroom).
- How long the routing endpoint takes to recover after an Availability Zone failure. Applications retry connections with a timeout (Limitations and considerations).
- How many collocations each member cluster should hold. Create more collocations than member clusters, and no more than you need (Planning collocations and headroom).
- The routing endpoint's limit on open connections or new connections per second. The routing layer adds capacity as the workload grows, and `@@max_connections` at the routing endpoint isn't that limit.
