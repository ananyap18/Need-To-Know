# Runbook: Settlement file mismatch

Owner: Payments team. Last tested 2026-10-12.

## Steps

Monitor the settlement-file-mismatch dashboard in Grafana for the affected region. If the error rate exceeds 5% for a duration of 5 minutes, immediately page the Payments on-call team to address the issue. Implement the necessary mitigation steps as outlined in the runbook. After resolving the problem, document a detailed timeline of the incident in the designated channel for transparency and future reference. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Kofi Mensah for further assistance and guidance.

## Mitigation

To mitigate a settlement file mismatch, pause the payout scheduler and replay the failed batch from the ledger to ensure data consistency and resolve the issue.
