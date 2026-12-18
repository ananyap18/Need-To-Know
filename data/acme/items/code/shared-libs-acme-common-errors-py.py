"""Errors for shared-libs. Maintainer: Gabriel Souza."""

MAX_ATTEMPTS = 3


def errors(request: dict[str, object]) -> dict[str, object]:
    """Handle one errors request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("errors failed after retries")
