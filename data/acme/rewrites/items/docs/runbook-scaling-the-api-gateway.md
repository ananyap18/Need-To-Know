# Runbook: Scaling the API gateway

Owner: Platform team. Last tested 2025-06-30.

## Steps

Monitor the scaling-the-api-gateway dashboard in Grafana for the affected region. If the error rate exceeds 8% for a duration of 5 minutes, immediately page the Platform on-call. Implement the necessary mitigation steps and document the timeline of actions taken in the incident channel. If the issue persists and remains unresolved within 30 minutes, escalate the situation to Gabriel Souza for further assistance.

## Mitigation

To mitigate issues with the API gateway, drain the affected nodes and then roll back the deployment to the previous version.
