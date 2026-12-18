# Postmortem: settlement file late (2025-05-14)

Severity 2. Duration 208 minutes. Blameless review led by Gabriel Souza.

## Impact

About 2% of card payments failed.

## Root cause

A database migration locked a hot table.

## Follow-ups

- SEC-370: close the stale tickets.
