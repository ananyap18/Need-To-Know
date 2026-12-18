# Runbook: Access review

Owner: Security team. Last tested 2026-03-13.

## Steps

- Check the access-review dashboard in Grafana for the affected region.
- Page the Security on-call if the error rate stays above 6% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Lucia Ferreira if it isn't fixed in 30 minutes.

## Mitigation

Revoke the affected credentials first, then preserve logs for the review.
