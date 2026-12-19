# Runbook: CI pipeline outage

Owner: Platform team. Last tested 2026-01-11.

## Steps

Monitor the ci-pipeline-outage dashboard in Grafana for the affected region. If the error rate remains above 7% for a duration of 5 minutes, immediately page the Platform on-call. Implement the necessary mitigation steps and document the timeline of events in the incident channel. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Fatima Zahra for further action.

## Mitigation

To mitigate a CI pipeline outage, first drain the affected nodes to ensure they are no longer processing work. Then, roll back the deployment to the previous stable version to restore service and investigate the root cause of the issue.
