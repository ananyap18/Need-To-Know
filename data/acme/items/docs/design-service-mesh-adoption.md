# Design: Service mesh adoption

Author: Gabriel Souza. Status: Draft.

## Problem

Service mesh adoption is needed because auditors asked for a complete trail.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 3 weeks.

## Alternatives considered

- Build it inside the monolith: rejected, slows every deploy.
- Buy a vendor product: rejected on cost.
