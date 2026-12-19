# Postmortem: webhook backlog (2026-05-18)

Postmortem: webhook backlog (2026-05-18)
Severity 2, duration 136 minutes, with a blameless review led by Mateo Rossi.

## Impact

Approximately 13% of card payments experienced failures, indicating a significant issue with the webhook processing system that required immediate attention and resolution.

## Root cause

The root cause of the webhook backlog was an expired certificate on an internal service, which prevented the service from establishing secure connections and processing webhook events properly.

## Follow-ups

Follow-up SEC-235 involves updating the runbook to address the webhook backlog, ensuring compliance and operational efficiency.
