# Design: Multi-region active-passive

Author: Chen Wei. Status: Accepted.

## Problem

Multi-region active-passive is needed because on-call load is too high.

## Proposal

We will introduce a dedicated service with its own datastore, rolled out behind a flag over 5 weeks.

## Alternatives considered

- Build it inside the monolith: rejected, slows every deploy.
- Buy a vendor product: rejected on cost.
