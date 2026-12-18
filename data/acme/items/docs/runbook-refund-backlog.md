# Runbook: Refund backlog

Owner: Payments team. Last tested 2026-09-23.

## Steps

- Check the refund-backlog dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 4% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Victor Alvarez if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
