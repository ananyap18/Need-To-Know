# Postmortem: settlement file late (2026-01-24)

Severity 2. Duration 96 minutes. Blameless review led by Mateo Rossi.

## Impact

About 9% of webhooks were late.

## Root cause

An expired certificate on an internal service.

## Response

The on-call followed runbook-warehouse-load-failure.

## Follow-ups

- DATA-115: book the design review.
