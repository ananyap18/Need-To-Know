"""Logging for shared-libs. Maintainer: Victor Alvarez."""

MAX_ATTEMPTS = 5


def logging(request: dict[str, object]) -> dict[str, object]:
    """Handle one logging request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("logging failed after retries")
