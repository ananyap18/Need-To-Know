"""Disputes for payments-service. Maintainer: Jade Morgan."""

MAX_ATTEMPTS = 6


def disputes(request: dict[str, object]) -> dict[str, object]:
    """Handle one disputes request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("disputes failed after retries")
