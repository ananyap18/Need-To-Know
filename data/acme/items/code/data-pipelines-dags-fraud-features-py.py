"""Fraud features for data-pipelines. Maintainer: Pia Schneider."""

MAX_ATTEMPTS = 3


def fraud_features(request: dict[str, object]) -> dict[str, object]:
    """Handle one fraud features request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("fraud_features failed after retries")
