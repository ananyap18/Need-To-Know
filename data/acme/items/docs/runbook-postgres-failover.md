# Runbook: Postgres failover

Owner: Platform team. Last tested 2025-09-25.

## Steps

- Check the postgres-failover dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Bob Tanaka if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
