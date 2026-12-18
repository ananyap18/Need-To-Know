"""Disputes for payments-service. Maintainer: Hana Kowalski."""

MAX_ATTEMPTS = 5


def disputes(request: dict[str, object]) -> dict[str, object]:
    """Handle one disputes request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("disputes failed after retries")
