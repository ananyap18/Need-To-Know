# Postmortem: payout delays (2025-05-13)

Severity 1. Duration 196 minutes. Blameless review led by Chen Wei.

## Impact

About 15% of webhooks were late.

## Root cause

An expired certificate on an internal service.

## Response

The on-call followed runbook-schema-change-in-source.

## Follow-ups

- DATA-106: book the design review.
