# Design: Ledger double-entry model

Ivan Novak, a draft author, outlines the ledger double-entry model design.

## Problem

The current approach fails during regional outages, necessitating a robust ledger double-entry model to ensure data integrity and availability.

## Proposal

We will adopt the managed offering from our cloud provider, rolled out over a 5-week period, with a flag for phased implementation.

## Alternatives considered

Alternatives considered included purchasing a vendor product, which was rejected due to cost, and building the solution within the existing monolithic architecture, which was also rejected as it slowed down every deployment process.
