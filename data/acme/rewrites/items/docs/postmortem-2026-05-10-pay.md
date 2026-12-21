# Postmortem: payments API latency (2026-05-10)

A severity 3 incident occurred, lasting 204 minutes, with a blameless review led by Chen Wei.

## Impact

Approximately 20% of dashboard requests resulted in errors due to the payments API latency issue on May 10, 2026.

## Root cause

The root cause of the payments API latency issue was a configuration change that removed a connection pool limit, leading to increased resource usage and slower response times.

## Follow-ups

Follow-up for ticket PAY-234 involves closing stale tickets related to the payments API latency issue reported on 2026-05-10.
