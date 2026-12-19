# Design: Metrics layer

Ravi Iyer designed the Metrics layer, which has been successfully shipped.

## Problem

The current approach fails during regional outages, necessitating a metrics layer to ensure reliability and maintainability.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over a period of 7 weeks. This phased approach will allow for gradual implementation and monitoring, ensuring a smooth transition without disrupting the current system.

## Alternatives considered

The alternatives considered for the metrics layer included doing nothing, which was rejected due to the growing risk, and building it inside the monolith, which was also rejected as it slowed down every deploy.
