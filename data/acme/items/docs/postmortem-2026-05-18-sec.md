# Postmortem: webhook backlog (2026-05-18)

Severity 2. Duration 136 minutes. Blameless review led by Mateo Rossi.

## Impact

About 13% of card payments failed.

## Root cause

An expired certificate on an internal service.

## Response

The on-call followed runbook-access-review.

## Follow-ups

- SEC-111: update the runbook.
