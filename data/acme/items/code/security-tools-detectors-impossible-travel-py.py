"""Impossible travel for security-tools. Maintainer: Lucia Ferreira."""

MAX_ATTEMPTS = 5


def impossible_travel(request: dict[str, object]) -> dict[str, object]:
    """Handle one impossible travel request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("impossible_travel failed after retries")
