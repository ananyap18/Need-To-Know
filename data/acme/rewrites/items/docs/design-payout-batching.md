# Design: Payout batching

Victor Alvarez, the author, has finalized the design for payout batching, which is now shipped.

## Problem

Payout batching is necessary to prevent merchants from encountering duplicate charges when retries occur, ensuring accurate and clean transaction processing.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 6 weeks. This phased approach allows for gradual implementation and testing, minimizing disruption to the current system while ensuring a smooth transition to the new payout batching functionality.

## Alternatives considered

The alternatives considered for the payout batching issue included doing nothing, which was rejected due to the growing risk, and purchasing a vendor product, which was also rejected on cost grounds.
