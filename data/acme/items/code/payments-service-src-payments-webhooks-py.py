"""Webhooks for payments-service. Maintainer: Victor Alvarez."""

MAX_ATTEMPTS = 2


def webhooks(request: dict[str, object]) -> dict[str, object]:
    """Handle one webhooks request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("webhooks failed after retries")
