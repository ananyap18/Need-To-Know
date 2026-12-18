"""Config for shared-libs. Maintainer: Hana Kowalski."""

MAX_ATTEMPTS = 7


def config(request: dict[str, object]) -> dict[str, object]:
    """Handle one config request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("config failed after retries")
