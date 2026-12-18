# Runbook: Certificate renewal

Owner: Platform team. Last tested 2025-05-17.

## Steps

- Check the certificate-renewal dashboard in Grafana for the affected region.
- Page the Platform on-call if the error rate stays above 8% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Fatima Zahra if it isn't fixed in 30 minutes.

## Mitigation

Drain the affected nodes, then roll the deployment back one version.
