# Design: Ephemeral preview environments

Chen Wei, the author, has finalized the design for ephemeral preview environments, marking it as shipped.

## Problem

The on-call load is currently too high, necessitating the implementation of ephemeral preview environments to alleviate the burden and improve efficiency.

## Proposal

We will adopt the managed offering from our cloud provider, which will be rolled out behind a flag over a period of 6 weeks.

## Alternatives considered

Alternatives considered included purchasing a vendor product, which was rejected due to cost, and doing nothing, which was also rejected as the risk of non-compliance continued to escalate.
