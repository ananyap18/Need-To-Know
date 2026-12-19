# Design: Audit log pipeline

Lucia Ferreira finalized the audit log pipeline design, marking it as shipped.

## Problem

The current audit log approach is vulnerable to regional outages, necessitating a more resilient pipeline to ensure data integrity and availability across all regions.

## Proposal

We will adopt the managed offering from our cloud provider, rolled out behind a flag over 2 weeks, allowing for a gradual transition and evaluation of its performance and suitability for our audit log pipeline.

## Alternatives considered

Several alternatives were considered for the audit log pipeline, including purchasing a vendor product and building it within the existing monolithic architecture. However, both options were rejected due to cost constraints and the potential to slow down deployments.
