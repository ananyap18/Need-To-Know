"""Ledger for payments-service. Maintainer: Kofi Mensah."""

MAX_ATTEMPTS = 6


def ledger(request: dict[str, object]) -> dict[str, object]:
    """Handle one ledger request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("ledger failed after retries")
