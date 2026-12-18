"""Feature flags for shared-libs. Maintainer: Gabriel Souza."""

MAX_ATTEMPTS = 5


def feature_flags(request: dict[str, object]) -> dict[str, object]:
    """Handle one feature flags request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("feature_flags failed after retries")
