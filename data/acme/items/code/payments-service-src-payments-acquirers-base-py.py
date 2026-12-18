"""Base for payments-service. Maintainer: Kofi Mensah."""

MAX_ATTEMPTS = 6


def base(request: dict[str, object]) -> dict[str, object]:
    """Handle one base request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("base failed after retries")
