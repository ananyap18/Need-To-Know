# Runbook: Leaked credential response

Owner: Security team. Last tested 2025-12-25.

## Steps

Monitor the leaked-credential-response dashboard in Grafana for the affected region. If the error rate remains above 2% for a duration of 5 minutes, immediately page the Security on-call for assistance. Implement the necessary mitigation steps to address the issue. After resolving the problem, document a detailed timeline of the incident in the designated channel. If the issue persists and remains unfixed after 30 minutes, escalate the situation to Lucia Ferreira for further action and oversight.

## Mitigation

Revoke the affected credentials immediately to prevent further unauthorized access, then preserve logs for thorough review and analysis.
