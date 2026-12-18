# Postmortem: payments API latency (2026-05-10)

Severity 3. Duration 204 minutes. Blameless review led by Chen Wei.

## Impact

About 20% of dashboard requests errored.

## Root cause

A configuration change removed a connection pool limit.

## Follow-ups

- PAY-234: close the stale tickets.
