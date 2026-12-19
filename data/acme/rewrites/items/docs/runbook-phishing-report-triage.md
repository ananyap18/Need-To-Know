# Runbook: Phishing report triage

Owner: Security team. Last tested 2025-11-23.

## Steps

When a phishing report is detected, the first step is to check the phishing-report-triage dashboard in Grafana for the affected region. If the error rate remains above 3% for a duration of 5 minutes, it is imperative to page the Security on-call for immediate attention. Following the initial assessment, implement the necessary mitigation strategies to address the issue. After the mitigation is in place, document a detailed timeline of the incident in the designated incident channel to ensure transparency and accountability. If the problem persists and remains unresolved within 30 minutes, it is crucial to escalate the situation to Mateo Rossi for further guidance and intervention.

## Mitigation

Immediately revoke the compromised credentials to prevent further unauthorized access. Subsequently, preserve all relevant logs for a comprehensive review to assess the extent of the phishing incident and identify any additional vulnerabilities.
