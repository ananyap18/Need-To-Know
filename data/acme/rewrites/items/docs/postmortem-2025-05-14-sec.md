# Postmortem: settlement file late (2025-05-14)

A settlement file was late on 2025-05-14, resulting in a severity of 2 and a duration of 208 minutes. The blameless review was conducted by Gabriel Souza.

## Impact

Approximately 2% of card transactions encountered failures due to the late settlement file on May 14, 2025.

## Root cause

The root cause of the settlement file being late was a database migration that inadvertently locked a critical, hot table, causing delays in processing and completing the necessary tasks.

## Follow-ups

Follow-ups include closing the stale SEC-370 tickets to ensure compliance and maintain operational efficiency.
