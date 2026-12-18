# Runbook: Phishing report triage

Owner: Security team. Last tested 2025-11-23.

## Steps

- Check the phishing-report-triage dashboard in Grafana for the affected region.
- Page the Security on-call if the error rate stays above 3% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Mateo Rossi if it isn't fixed in 30 minutes.

## Mitigation

Revoke the affected credentials first, then preserve logs for the review.
