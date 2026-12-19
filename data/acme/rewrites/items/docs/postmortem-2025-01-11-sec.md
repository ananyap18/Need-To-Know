# Postmortem: login failures (2025-01-11)

1 | 158 | Chen Wei: A severity 1 incident lasting 158 minutes was investigated by Chen Wei in a blameless review.

## Impact

Approximately 9% of webhooks experienced delays, resulting in minor disruptions to the overall system performance and user experience.

## Root cause

The root cause of the login failures on January 11, 2025, was an expired certificate on an internal service, which disrupted authentication processes and prevented users from accessing the system.

## Follow-ups

Follow-up on SEC-208 involves closing the stale tickets related to the login failures incident on 2025-01-11 to ensure all issues are resolved and tracked.
