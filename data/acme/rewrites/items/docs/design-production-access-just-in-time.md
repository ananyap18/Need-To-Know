# Design: Production access just-in-time

Lucia Ferreira, the author, confirms the status of the Design: Production access just-in-time project as "Shipped," signifying its successful completion and deployment.

## Problem

Merchants are experiencing duplicate charges when retrying transactions due to the current production access model. To address this issue, a just-in-time production access system is required, ensuring that only authorized personnel can access production resources when needed, thereby preventing duplicate charges and maintaining the integrity of the transaction process.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over a period of 7 weeks. This phased approach will allow for gradual implementation and testing, ensuring a smooth transition and minimizing disruption to the current system.

## Alternatives considered

Alternatives considered included doing nothing, which was rejected due to the growing risk, and building the production access system inside the existing monolithic architecture, which was also rejected as it would slow down every deployment.
