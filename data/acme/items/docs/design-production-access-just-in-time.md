# Design: Production access just-in-time

Author: Lucia Ferreira. Status: Shipped.

## Problem

Production access just-in-time is needed because merchants see duplicate charges on retries.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 7 weeks.

## Alternatives considered

- Do nothing: rejected, risk keeps growing.
- Build it inside the monolith: rejected, slows every deploy.
