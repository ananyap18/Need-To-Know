# Postmortem: settlement file late (2026-02-02)

Severity 2. Duration 48 minutes. Blameless review led by Ivan Novak.

## Impact

About 28% of dashboard requests errored.

## Root cause

A database migration locked a hot table.

## Response

The on-call followed runbook-kubernetes-node-rotation.

## Follow-ups

- PLAT-114: write the rollout plan.
