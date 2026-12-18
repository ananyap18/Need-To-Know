# Runbook: CI pipeline outage

Owner: Platform team. Last tested 2026-01-11.

## Steps

- Check the ci-pipeline-outage dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 7% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Fatima Zahra if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
