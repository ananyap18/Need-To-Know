# Design: Idempotency keys for the payments API

Author: Victor Alvarez. Status: Draft.

## Problem

Idempotency keys for the payments API is needed because on-call load is too high.

## Proposal

We will introduce a dedicated service with its own datastore, rolled out behind a flag over 7 weeks.

## Alternatives considered

- Buy a vendor product: rejected on cost.
- Buy a vendor product: rejected on cost.
