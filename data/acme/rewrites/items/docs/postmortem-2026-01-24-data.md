# Postmortem: settlement file late (2026-01-24)

Postmortem: settlement file late on 2026-01-24. Severity 2, duration 96 minutes. Blameless review conducted by Mateo Rossi.

## Impact

Approximately 9% of the webhooks were late, resulting in delayed processing and potential disruptions to downstream systems, requiring additional troubleshooting and manual intervention to resolve the issues caused by the late files.

## Root cause

The root cause of the settlement file being late on January 24, 2026, was an expired certificate on an internal service, which prevented the necessary authentication and communication between systems, leading to delays in processing and delivery.

## Follow-ups

Follow-up on DATA-344: Schedule the design review as soon as possible to ensure timely completion of the project and avoid further delays.
