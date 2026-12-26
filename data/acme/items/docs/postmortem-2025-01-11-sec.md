# Postmortem: login failures (2025-01-11)

Severity 1. Duration 158 minutes. Blameless review led by Chen Wei.

## Impact

About 9% of webhooks were late.

## Root cause

An expired certificate on an internal service.

## Response

The on-call followed runbook-phishing-report-triage.

## Follow-ups

- SEC-114: close the stale tickets.
