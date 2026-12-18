# Design: Zero-trust access proxy

Author: Lucia Ferreira. Status: Shipped.

## Problem

Zero-trust access proxy is needed because the current approach doesn't survive a regional outage.

## Proposal

We will introduce a dedicated service with its own datastore, rolled out behind a flag over 2 weeks.

## Alternatives considered

- Do nothing: rejected, risk keeps growing.
- Do nothing: rejected, risk keeps growing.
