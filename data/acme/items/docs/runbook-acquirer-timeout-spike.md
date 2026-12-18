# Runbook: Acquirer timeout spike

Owner: Payments team. Last tested 2025-10-29.

## Steps

- Check the acquirer-timeout-spike dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Ivan Novak if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
