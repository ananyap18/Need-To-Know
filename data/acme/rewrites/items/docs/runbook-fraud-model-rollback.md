# Runbook: Fraud model rollback

Owner: Data team. Last tested 2025-04-04.

## Steps

To address a potential fraud model rollback issue, first, check the fraud-model-rollback dashboard in Grafana for the affected region. If the error rate remains above 5% for a duration of 5 minutes, page the Data on-call team for immediate attention. Implement the necessary mitigation steps to resolve the issue, and document the timeline of actions taken in the incident channel for transparency and accountability. If the problem persists and is not resolved within 30 minutes, escalate the situation to Noor Siddiqui for further guidance and intervention.

## Mitigation

Re-run the failed job from the last known good checkpoint and mark the gap to restore the fraud model to a stable state.
