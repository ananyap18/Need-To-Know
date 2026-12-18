"""Idempotency for payments-service. Maintainer: Hana Kowalski."""

MAX_ATTEMPTS = 6


def idempotency(request: dict[str, object]) -> dict[str, object]:
    """Handle one idempotency request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("idempotency failed after retries")
