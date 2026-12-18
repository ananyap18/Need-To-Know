# Runbook: Fraud model rollback

Owner: Data team. Last tested 2025-04-04.

## Steps

- Check the fraud-model-rollback dashboard in Grafana for the affected region.
- Page the Data on-call if the error rate stays above 5% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Noor Siddiqui if it isn't fixed in 30 minutes.

## Mitigation

Re-run the failed job from the last good checkpoint and mark the gap.
