# Runbook: Scaling the API gateway

Owner: Platform team. Last tested 2025-06-30.

## Steps

- Check the scaling-the-api-gateway dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 8% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Gabriel Souza if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
