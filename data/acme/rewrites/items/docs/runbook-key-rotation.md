# Runbook: Key rotation

Owner: Security team. Last tested 2026-03-17.

## Steps

To address the key rotation issue, first, check the key-rotation dashboard in Grafana for the affected region. If the error rate remains above 8% for a duration of 5 minutes, page the Security on-call for assistance. Implement the necessary mitigation steps and document the timeline of actions taken in the incident channel. If the problem persists and remains unresolved within 30 minutes, escalate the situation to Mateo Rossi for further intervention and resolution.

## Mitigation

To mitigate the risk of compromised credentials, immediately revoke the affected credentials and preserve all relevant logs for thorough review and analysis.
