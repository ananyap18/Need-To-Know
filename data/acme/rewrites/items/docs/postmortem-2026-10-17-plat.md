# Postmortem: payout delays (2026-10-17)

A severity 3 issue occurred, lasting 186 minutes, resulting in payout delays. Lucia Ferreira led the blameless review to investigate and resolve the problem.

## Impact

Approximately 2% of the webhooks experienced delays, resulting in a minor impact on the overall system performance and user experience.

## Root cause

The root cause of the payout delays was an unexpected change to the acquirer's API, which disrupted the integration and processing of payments.

## Follow-ups

PLAT-288 involves closing the stale tickets to ensure all outstanding issues are resolved and prevent further delays in the payout process.
