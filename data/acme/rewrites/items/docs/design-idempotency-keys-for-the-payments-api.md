# Design: Idempotency keys for the payments API

Victor Alvarez, as the author, drafted the design for idempotency keys in the payments API.

## Problem

The payments API is experiencing excessive on-call load, necessitating the implementation of idempotency keys to ensure reliable and consistent processing of requests.

## Proposal

We will introduce a dedicated service with its own datastore, rolled out behind a flag over 7 weeks. This phased rollout will ensure a smooth transition and minimize disruption to the existing system.

## Alternatives considered

The design team considered purchasing a vendor product for idempotency keys in the payments API but rejected it due to high costs.
