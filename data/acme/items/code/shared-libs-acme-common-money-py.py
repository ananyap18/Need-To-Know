"""Money for shared-libs. Maintainer: Pia Schneider."""

MAX_ATTEMPTS = 4


def money(request: dict[str, object]) -> dict[str, object]:
    """Handle one money request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("money failed after retries")
