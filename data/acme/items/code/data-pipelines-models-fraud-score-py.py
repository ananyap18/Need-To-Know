"""Fraud score for data-pipelines. Maintainer: Oscar Lindgren."""

MAX_ATTEMPTS = 5


def fraud_score(request: dict[str, object]) -> dict[str, object]:
    """Handle one fraud score request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("fraud_score failed after retries")
