# Runbook: 3-D Secure errors

Owner: Payments team. Last tested 2025-04-01.

## Steps

In the event of 3-D Secure errors, first check the 3-d-secure-errors dashboard in Grafana for the affected region. If the error rate exceeds 4% for a duration of 5 minutes, page the Payments on-call team for immediate attention. Implement the necessary mitigation steps to address the issue. After resolving the problem, document a detailed timeline of the incident in the designated channel for transparency and future reference. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Victor Alvarez for further guidance and support.

## Mitigation

To mitigate 3-D Secure errors, pause the payout scheduler and replay the failed batch from the ledger to ensure successful processing.
