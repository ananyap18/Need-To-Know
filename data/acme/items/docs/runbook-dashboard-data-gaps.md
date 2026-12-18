# Runbook: Dashboard data gaps

Owner: Data team. Last tested 2025-03-31.

## Steps

- Check the dashboard-data-gaps dashboard in Grafana for the affected region.
- Page the Data on-call if the error rate stays above 2% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Pia Schneider if it isn't fixed in 30 minutes.

## Mitigation

Re-run the failed job from the last good checkpoint and mark the gap.
