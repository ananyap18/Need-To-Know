# Design: Customer card data tokenization

Author: Mateo Rossi. Status: Shipped.

## Problem

Customer card data tokenization is needed because on-call load is too high.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 2 weeks.

## Alternatives considered

- Buy a vendor product: rejected on cost.
- Do nothing: rejected, risk keeps growing.
