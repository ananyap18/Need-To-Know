# Design: Event streaming to the warehouse

Author: Pia Schneider. Status: Accepted.

## Problem

Event streaming to the warehouse is needed because the current approach doesn't survive a regional outage.

## Proposal

We will introduce a dedicated service with its own datastore, rolled out behind a flag over 4 weeks.

## Alternatives considered

- Buy a vendor product: rejected on cost.
- Build it inside the monolith: rejected, slows every deploy.
