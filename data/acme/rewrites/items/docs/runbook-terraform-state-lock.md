# Runbook: Terraform state lock

Owner: Platform team. Last tested 2025-11-24.

## Steps

Monitor the terraform-state-lock dashboard in Grafana for the affected region. If the error rate remains above 4% for 5 minutes, page the Platform on-call and initiate the mitigation steps. Document the timeline of actions taken in the incident channel. If the issue persists and is not resolved within 30 minutes, escalate the situation to Chen Wei for further assistance.

## Mitigation

Mitigation involves draining the affected nodes and rolling back the deployment to the previous version to resolve the issue.
