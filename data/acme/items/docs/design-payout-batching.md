# Design: Payout batching

Author: Victor Alvarez. Status: Shipped.

## Problem

Payout batching is needed because merchants see duplicate charges on retries.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 6 weeks.

## Alternatives considered

- Do nothing: rejected, risk keeps growing.
- Buy a vendor product: rejected on cost.
