# Postmortem: login failures (2025-07-30)

Severity 3. Duration 230 minutes. Blameless review led by Mateo Rossi.

## Impact

About 16% of card payments failed.

## Root cause

An acquirer changed its API without notice.

## Follow-ups

- DATA-171: update the runbook.
