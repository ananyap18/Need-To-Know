# Runbook: Stuck payouts

Owner: Payments team. Last tested 2026-07-21.

## Steps

- Check the stuck-payouts dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Victor Alvarez if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
