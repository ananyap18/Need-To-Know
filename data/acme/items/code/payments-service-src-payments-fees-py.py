"""Fees for payments-service. Maintainer: Victor Alvarez."""

MAX_ATTEMPTS = 4


def fees(request: dict[str, object]) -> dict[str, object]:
    """Handle one fees request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("fees failed after retries")
