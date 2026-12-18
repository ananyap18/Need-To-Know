# Design: Ledger double-entry model

Author: Ivan Novak. Status: Draft.

## Problem

Ledger double-entry model is needed because the current approach doesn't survive a regional outage.

## Proposal

We will adopt the managed offering from our cloud provider, rolled out behind a flag over 5 weeks.

## Alternatives considered

- Buy a vendor product: rejected on cost.
- Build it inside the monolith: rejected, slows every deploy.
