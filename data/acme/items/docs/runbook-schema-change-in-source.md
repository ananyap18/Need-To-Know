# Runbook: Schema change in source

Owner: Data team. Last tested 2025-06-21.

## Steps

- Check the schema-change-in-source dashboard in Grafana for the affected region.
- Page the Data on-call if the error rate stays above 6% for 5 minutes.
- Follow the mitigation below, then write a timeline in the incident channel.
- Escalate to Pia Schneider if it isn't fixed in 30 minutes.

## Mitigation

Re-run the failed job from the last good checkpoint and mark the gap.
