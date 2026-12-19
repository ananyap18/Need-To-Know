# Runbook: Late daily metrics

Owner: Data team. Last tested 2026-01-03.

## Steps

When encountering late daily metrics issues, first check the late-daily-metrics dashboard in Grafana for the affected region. If the error rate remains above 2% for 5 minutes, page the Data on-call to initiate the mitigation process. Document a detailed timeline of the incident in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Noor Siddiqui for further action.

## Mitigation

To mitigate the issue of late daily metrics, re-run the failed job from the last good checkpoint and mark the gap in the system to ensure data consistency and accuracy.
