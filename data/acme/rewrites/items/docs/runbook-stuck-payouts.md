# Runbook: Stuck payouts

Owner: Payments team. Last tested 2026-07-21.

## Steps

To address stuck payouts, first check the stuck-payouts dashboard in Grafana for the affected region. If the error rate remains above 2% for 5 minutes, page the Payments on-call. Follow the mitigation steps outlined in the runbook, and document a detailed timeline in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Victor Alvarez for further action.

## Mitigation

To mitigate stuck payouts, pause the payout scheduler and replay the failed batch from the ledger to resolve the issue.
