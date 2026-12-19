# Runbook: Dashboard data gaps

Owner: Data team. Last tested 2025-03-31.

## Steps

Monitor the dashboard-data-gaps dashboard in Grafana for the affected region. If the error rate remains above 2% for 5 minutes, page the Data on-call and follow the mitigation steps. Document the timeline in the incident channel. If the issue is not resolved within 30 minutes, escalate the situation to Pia Schneider for further action.

## Mitigation

To mitigate dashboard data gaps, re-run the failed job from the last good checkpoint and mark the gap in the system to ensure data consistency and accuracy.
