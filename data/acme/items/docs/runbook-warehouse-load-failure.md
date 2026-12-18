# Runbook: Warehouse load failure

Owner: Data team. Last tested 2026-09-19.

## Steps

- Check the warehouse-load-failure dashboard in Grafana for the affected region.
- Page the Data on-call if the error rate stays above 8% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Noor Siddiqui if it isn't fixed in 30 minutes.

## Mitigation

Re-run the failed job from the last good checkpoint and mark the gap.
