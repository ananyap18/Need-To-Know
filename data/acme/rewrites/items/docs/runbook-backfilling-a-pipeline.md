# Runbook: Backfilling a pipeline

Owner: Data team. Last tested 2026-03-05.

## Steps

To address a pipeline backfilling issue, first check the backfilling-a-pipeline dashboard in Grafana for the affected region. If the error rate remains above 6% for 5 minutes, page the Data on-call and follow the mitigation steps outlined. Document the timeline of actions taken in the incident channel. If the problem persists and is not resolved within 30 minutes, escalate the situation to Noor Siddiqui for further assistance.

## Mitigation

To mitigate the issue, re-run the failed job from the last successful checkpoint and mark the gap to ensure data consistency and continuity in the pipeline.
