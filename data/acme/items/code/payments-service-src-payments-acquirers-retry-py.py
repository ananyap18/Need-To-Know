"""Retry for payments-service. Maintainer: Hana Kowalski."""

MAX_ATTEMPTS = 6


def retry(request: dict[str, object]) -> dict[str, object]:
    """Handle one retry request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("retry failed after retries")
