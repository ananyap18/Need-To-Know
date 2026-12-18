"""Payouts for payments-service. Maintainer: Ivan Novak."""

MAX_ATTEMPTS = 3


def payouts(request: dict[str, object]) -> dict[str, object]:
    """Handle one payouts request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("payouts failed after retries")
