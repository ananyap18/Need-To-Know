# Runbook: Refund backlog

Owner: Payments team. Last tested 2026-09-23.

## Steps

Monitor the refund-backlog dashboard in Grafana for the affected region. If the error rate remains above 4% for 5 minutes, page the Payments on-call. Implement the necessary mitigation steps and document the timeline in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Victor Alvarez for further action.

## Mitigation

To mitigate the refund backlog, temporarily halt the payout scheduler and manually replay the failed batch from the ledger to ensure all transactions are processed correctly.
