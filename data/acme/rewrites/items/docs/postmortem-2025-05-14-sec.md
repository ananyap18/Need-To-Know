# Postmortem: settlement file late (2025-05-14)

A settlement file was late on 2025-05-14, resulting in a severity of 2 and a duration of 208 minutes. The blameless review was conducted by Gabriel Souza.

## Impact

Approximately 2% of card transactions encountered failures due to the late settlement file on May 14, 2025.

## Root cause

The root cause of the settlement file being late was a database migration that inadvertently locked a critical, hot table, causing delays in processing and completing the necessary tasks.

## Response

The on-call followed the runbook-access-review process to address the late settlement file on 2025-05-14.

## Follow-ups

SEC-111 involves closing the stale tickets identified in the postmortem for the settlement file late on 2025-05-14, ensuring all outstanding issues are resolved promptly.
