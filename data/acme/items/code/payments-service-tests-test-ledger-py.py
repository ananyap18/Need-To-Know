"""Test ledger for payments-service. Maintainer: Jade Morgan."""

MAX_ATTEMPTS = 6


def test_ledger(request: dict[str, object]) -> dict[str, object]:
    """Handle one test ledger request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("test_ledger failed after retries")
