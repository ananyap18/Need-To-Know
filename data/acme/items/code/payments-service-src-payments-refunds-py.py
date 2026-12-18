"""Refunds for payments-service. Maintainer: Ivan Novak."""

MAX_ATTEMPTS = 4


def refunds(request: dict[str, object]) -> dict[str, object]:
    """Handle one refunds request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("refunds failed after retries")
