# Runbook: Warehouse load failure

Owner: Data team. Last tested 2026-09-19.

## Steps

Monitor the warehouse-load-failure dashboard in Grafana for the affected region. If the error rate exceeds 8% for a duration of 5 minutes, immediately page the Data on-call. Implement the necessary mitigation steps and document a detailed timeline in the incident channel. If the issue remains unresolved after 30 minutes, escalate the situation to Noor Siddiqui for further assistance.

## Mitigation

To mitigate a warehouse load failure, re-run the job from the last successful checkpoint and mark the gap to ensure data consistency and integrity.
