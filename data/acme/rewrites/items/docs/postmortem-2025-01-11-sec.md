# Postmortem: login failures (2025-01-11)

On January 11, 2025, a severity 1 incident lasted 158 minutes, resulting from login failures. Chen Wei led a blameless review to investigate and resolve the issue.

## Impact

Approximately 9% of webhooks experienced delays, impacting overall system performance and user experience.

## Root cause

The root cause of the login failures on January 11, 2025, was an expired certificate on an internal service, which disrupted authentication processes and prevented users from accessing the system.

## Response

The on-call followed the runbook-phishing-report-triage process to address the login failures reported on 2025-01-11.

## Follow-ups

SEC-114 involves closing stale tickets related to the login failures incident on 2025-01-11. This follow-up action is crucial to maintain ticket management efficiency and ensure that all unresolved issues are addressed promptly.
