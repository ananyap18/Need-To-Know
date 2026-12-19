# Runbook: Schema change in source

Owner: Data team. Last tested 2025-06-21.

## Steps

To address a schema change in the source, first check the schema-change-in-source dashboard in Grafana for the affected region. If the error rate remains above 6% for 5 minutes, page the Data on-call and follow the mitigation steps outlined. After successfully mitigating the issue, document a detailed timeline in the incident channel. If the problem persists and is not resolved within 30 minutes, escalate the situation to Pia Schneider for further assistance.

## Mitigation

To mitigate the issue caused by the schema change in the source, re-run the failed job from the last known good checkpoint and mark the gap to ensure data consistency and integrity.
