# Runbook: Chargeback import failure

Owner: Payments team. Last tested 2025-03-22.

## Steps

- Check the chargeback-import-failure dashboard in Grafana for the affected region.
- Page the Payments on-call if the error rate stays above 9% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Hana Kowalski if it isn't fixed in 30 minutes.

## Mitigation

Pause the payout scheduler, replay the failed batch from the ledger.
