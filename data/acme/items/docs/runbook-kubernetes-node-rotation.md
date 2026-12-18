# Runbook: Kubernetes node rotation

Owner: Platform team. Last tested 2025-11-04.

## Steps

- Check the kubernetes-node-rotation dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Chen Wei if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
