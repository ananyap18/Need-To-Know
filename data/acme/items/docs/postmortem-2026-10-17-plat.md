# Postmortem: payout delays (2026-10-17)

Severity 3. Duration 186 minutes. Blameless review led by Lucia Ferreira.

## Impact

About 2% of webhooks were late.

## Root cause

An acquirer changed its API without notice.

## Follow-ups

- PLAT-288: close the stale tickets.
