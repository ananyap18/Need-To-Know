# Runbook: Suspicious login investigation

Owner: Security team. Last tested 2026-06-06.

## Steps

To investigate a suspicious login event, first access the suspicious-login-investigation dashboard in Grafana for the affected region. Monitor the error rate closely; if it remains above 8% for a duration of 5 minutes, initiate the necessary mitigation steps. Document a detailed timeline of the incident in the designated channel. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Lucia Ferreira for further assistance.

## Mitigation

Immediately revoke the compromised credentials to prevent further unauthorized access, then securely preserve the associated logs for thorough review and analysis.
