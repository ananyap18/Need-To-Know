# Runbook: Chargeback import failure

Owner: Payments team. Last tested 2025-03-22.

## Steps

Monitor the chargeback-import-failure dashboard in Grafana for the affected region. If the error rate exceeds 9% and remains above this threshold for 5 minutes, page the Payments on-call team. Implement the necessary mitigation steps and document the timeline of actions taken in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Hana Kowalski for further assistance.

## Mitigation

To mitigate chargeback import failures, pause the payout scheduler and replay the failed batch from the ledger to ensure data integrity and correct processing.
