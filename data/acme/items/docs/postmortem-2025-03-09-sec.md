# Postmortem: settlement file late (2025-03-09)

Severity 2. Duration 194 minutes. Blameless review led by Mateo Rossi.

## Impact

About 20% of card payments failed.

## Root cause

A configuration change removed a connection pool limit.

## Response

The on-call followed runbook-phishing-report-triage.

## Follow-ups

- SEC-115: book the design review.
