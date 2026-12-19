# Runbook: Kubernetes node rotation

Owner: Platform team. Last tested 2025-11-04.

## Steps

Monitor the Kubernetes node rotation dashboard in Grafana for the affected region. If the error rate remains above 2% for 5 minutes, page the Platform on-call for assistance. Implement the necessary mitigation steps and document the timeline of actions taken in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Chen Wei for further investigation and resolution.

## Mitigation

Mitigation involves draining the affected Kubernetes nodes and rolling back the deployment to the previous version to resolve the issue.
