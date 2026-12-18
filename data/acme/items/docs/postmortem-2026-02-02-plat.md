# Postmortem: settlement file late (2026-02-02)

Severity 2. Duration 48 minutes. Blameless review led by Ivan Novak.

## Impact

About 28% of dashboard requests errored.

## Root cause

A database migration locked a hot table.

## Follow-ups

- PLAT-343: write the rollout plan.
