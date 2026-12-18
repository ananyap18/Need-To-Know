# Design: Feature store for fraud

Author: Oscar Lindgren. Status: Shipped.

## Problem

Feature store for fraud is needed because the current approach doesn't survive a regional outage.

## Proposal

We will move the logic into a shared library, rolled out behind a flag over 4 weeks.

## Alternatives considered

- Build it inside the monolith: rejected, slows every deploy.
- Build it inside the monolith: rejected, slows every deploy.
