# Postmortem: payout delays (2025-05-13)

1 | 196 | Chen Wei led a blameless review to address the payout delays, which lasted 196 minutes.

## Impact

Approximately 15% of the webhooks experienced delays, resulting in a noticeable impact on the overall system performance and user experience.

## Root cause

The root cause of the payout delays was an expired certificate on an internal service, which disrupted the authentication and communication processes required for timely payouts.

## Follow-ups

Follow-up on DATA-125 involves scheduling the design review as planned, ensuring all stakeholders are notified, and confirming the meeting details with the project manager.
