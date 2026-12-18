# Design: Metrics layer

Author: Ravi Iyer. Status: Shipped.

## Problem

Metrics layer is needed because the current approach doesn't survive a regional outage.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 7 weeks.

## Alternatives considered

- Do nothing: rejected, risk keeps growing.
- Build it inside the monolith: rejected, slows every deploy.
