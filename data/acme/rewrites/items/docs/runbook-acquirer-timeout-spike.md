# Runbook: Acquirer timeout spike

Owner: Payments team. Last tested 2025-10-29.

## Steps

Monitor the acquirer-timeout-spike dashboard in Grafana for the affected region. If the error rate remains above 2% for 5 minutes, page the Payments on-call team for assistance. Implement the necessary mitigation steps and document the timeline of events in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Ivan Novak for further action.

## Mitigation

To mitigate a timeout spike in the Acquirer, pause the payout scheduler and replay the failed batch from the ledger to ensure successful processing.
