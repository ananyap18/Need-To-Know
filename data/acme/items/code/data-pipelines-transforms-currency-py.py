"""Currency for data-pipelines. Maintainer: Noor Siddiqui."""

MAX_ATTEMPTS = 7


def currency(request: dict[str, object]) -> dict[str, object]:
    """Handle one currency request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("currency failed after retries")
