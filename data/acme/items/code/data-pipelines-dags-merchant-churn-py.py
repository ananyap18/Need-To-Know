"""Merchant churn for data-pipelines. Maintainer: Pia Schneider."""

MAX_ATTEMPTS = 2


def merchant_churn(request: dict[str, object]) -> dict[str, object]:
    """Handle one merchant churn request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("merchant_churn failed after retries")
