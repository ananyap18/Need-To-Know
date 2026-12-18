# Runbook: Suspicious login investigation

Owner: Security team. Last tested 2026-06-06.

## Steps

- Check the suspicious-login-investigation dashboard in Grafana for the affected region.
- Page the Security on-call if the error rate stays above 8% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Lucia Ferreira if it isn't fixed in 30 minutes.

## Mitigation

Revoke the affected credentials first, then preserve logs for the review.
