# Runbook: 3-D Secure errors

Owner: Payments team. Last tested 2025-04-01.

## Steps

- Check the 3-d-secure-errors dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 4% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Victor Alvarez if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
