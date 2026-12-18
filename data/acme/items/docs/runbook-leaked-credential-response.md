# Runbook: Leaked credential response

Owner: Security team. Last tested 2025-12-25.

## Steps

- Check the leaked-credential-response dashboard in Grafana for the affected region.
- Page the Security on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Lucia Ferreira if it isn't fixed in 30 minutes.

## Mitigation

Revoke the affected credentials first, then preserve logs for the review.
