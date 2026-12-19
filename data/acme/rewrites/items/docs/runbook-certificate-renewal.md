# Runbook: Certificate renewal

Owner: Platform team. Last tested 2025-05-17.

## Steps

To address a certificate renewal issue, first check the certificate-renewal dashboard in Grafana for the affected region. If the error rate exceeds 8% and remains above this threshold for 5 minutes, page the Platform on-call for assistance. Implement the necessary mitigation steps to resolve the issue. After the problem is fixed, document a detailed timeline of the incident in the designated channel for review. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Fatima Zahra for further action and oversight.

## Mitigation

Mitigation involves draining the affected nodes and rolling back the deployment to the previous version to address the certificate renewal issue.
