# Postmortem: settlement file late (2026-01-24)

A settlement file was late on 2026-01-24, resulting in a severity 2 issue lasting 96 minutes. The blameless review was conducted by Mateo Rossi.

## Impact

Approximately 9% of the webhooks were late, resulting in delayed notifications and potential disruptions to the services they were intended to support.

## Root cause

The root cause of the settlement file being late on January 24, 2026, was an expired certificate on an internal service, which prevented the necessary authentication and communication between systems, leading to delays in processing and delivery.

## Response

The on-call followed the runbook-warehouse-load-failure procedure to address the late settlement file issue on 2026-01-24.

## Follow-ups

DATA-115 involves scheduling the design review to ensure all aspects are thoroughly examined and documented, addressing any potential delays in the settlement file.
