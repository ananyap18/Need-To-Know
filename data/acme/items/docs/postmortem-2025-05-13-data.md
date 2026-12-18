# Postmortem: payout delays (2025-05-13)

Severity 1. Duration 196 minutes. Blameless review led by Chen Wei.

## Impact

About 15% of webhooks were late.

## Root cause

An expired certificate on an internal service.

## Follow-ups

- DATA-125: book the design review.
