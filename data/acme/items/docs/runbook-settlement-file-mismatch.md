# Runbook: Settlement file mismatch

Owner: Payments team. Last tested 2026-10-12.

## Steps

- Check the settlement-file-mismatch dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 5% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Kofi Mensah if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
