# Postmortem: payout delays (2025-05-13)

The payout delays, rated as Severity 1, lasted for 196 minutes. A blameless review was conducted by Chen Wei.

## Impact

Approximately 15% of the webhooks experienced delays, impacting the overall system performance and user experience.

## Root cause

The root cause of the payout delays was an expired certificate on an internal service, which disrupted the authentication and communication processes required for timely payouts.

## Follow-ups

Follow-up on DATA-125 involves scheduling the design review to address any issues identified during the project and ensure timely completion.
