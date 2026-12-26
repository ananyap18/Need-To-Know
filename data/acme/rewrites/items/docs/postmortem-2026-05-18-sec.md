# Postmortem: webhook backlog (2026-05-18)

A severity 2 incident lasted 136 minutes, resulting in a blameless review led by Mateo Rossi.

## Impact

Approximately 13% of card payments experienced failure due to the webhook backlog issue on May 18, 2026.

## Root cause

The root cause of the webhook backlog was an expired certificate on an internal service, which prevented the service from establishing secure connections and processing webhook events properly.

## Response

The on-call followed the runbook-access-review process to address the webhook backlog.

## Follow-ups

SEC-111 requires updating the runbook to ensure proper handling of the webhook backlog, addressing the 111 incidents reported on 2026-05-18.
