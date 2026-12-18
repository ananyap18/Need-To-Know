# Design: Audit log pipeline

Author: Lucia Ferreira. Status: Shipped.

## Problem

Audit log pipeline is needed because the current approach doesn't survive a regional outage.

## Proposal

We will adopt the managed offering from our cloud provider, rolled out behind a flag over 2 weeks.

## Alternatives considered

- Buy a vendor product: rejected on cost.
- Build it inside the monolith: rejected, slows every deploy.
