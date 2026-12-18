"""Tracing for shared-libs. Maintainer: Mateo Rossi."""

MAX_ATTEMPTS = 6


def tracing(request: dict[str, object]) -> dict[str, object]:
    """Handle one tracing request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("tracing failed after retries")
