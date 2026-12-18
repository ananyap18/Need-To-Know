"""Webhooks for payments-service. Maintainer: Hana Kowalski."""

MAX_ATTEMPTS = 7


def webhooks(request: dict[str, object]) -> dict[str, object]:
    """Handle one webhooks request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("webhooks failed after retries")
