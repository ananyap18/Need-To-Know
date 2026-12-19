# Runbook: Postgres failover

Owner: Platform team. Last tested 2025-09-25.

## Steps

The first step in the failover process is to check the PostgreSQL dashboard in Grafana for the affected region. If the error rate remains above 2% for a duration of 5 minutes, it is imperative to page the Platform on-call for immediate attention. Following the initial assessment, the team should proceed with the necessary mitigation steps. It is crucial to document a detailed timeline of actions taken in the incident channel to ensure transparency and accountability. If the issue persists and remains unresolved within 30 minutes, escalation to Bob Tanaka is required to expedite the resolution process and prevent further disruptions.

## Mitigation

To mitigate the issue, first drain the affected nodes to ensure no new connections are established. Then, roll back the deployment to the previous stable version to restore service and allow for further investigation and resolution.
