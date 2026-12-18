# Runbook: Terraform state lock

Owner: Platform team. Last tested 2025-11-24.

## Steps

- Check the terraform-state-lock dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 4% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Chen Wei if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
