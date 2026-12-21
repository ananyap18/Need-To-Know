# Design: Production access just-in-time

Lucia Ferreira finalized the design for production access just-in-time, marking the project as shipped.

## Problem

Merchants are experiencing duplicate charges when retrying transactions due to the current production access model. To address this issue, a just-in-time production access system is required, ensuring that only authorized personnel can access production resources when needed, thereby preventing duplicate charges and maintaining the integrity of the transaction process.

## Proposal

We will reuse the existing queue and add an outbox table, rolled out behind a flag over 7 weeks. This phased approach allows for gradual implementation and testing, ensuring stability and minimal disruption to the system.

## Alternatives considered

Alternatives considered included doing nothing, which was rejected due to the growing risk, and building the production access system inside the existing monolithic architecture, which was also rejected as it would slow down every deployment.
