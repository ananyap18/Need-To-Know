# Postmortem: settlement file late (2025-05-14)

2 | 208 | Gabriel Souza: A severity 2 issue occurred, lasting 208 minutes, resulting in a late settlement file on 2025-05-14. A blameless review was conducted by Gabriel Souza to identify and address the root cause.

## Impact

Approximately 2% of card transactions were unsuccessful due to the late settlement file, resulting in payment failures for customers.

## Root cause

The root cause of the settlement file being late was a database migration that inadvertently locked a critical, hot table, causing delays in processing and completing the necessary tasks.

## Follow-ups

Follow-up 370: Close the stale tickets related to the settlement file being late on 2025-05-14 to ensure compliance and maintain accurate records.
