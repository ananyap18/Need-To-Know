# Postmortem: login failures (2025-01-11)

Severity 1. Duration 158 minutes. Blameless review led by Chen Wei.

## Impact

About 9% of webhooks were late.

## Root cause

An expired certificate on an internal service.

## Follow-ups

- SEC-208: close the stale tickets.
