"""Feature flags for shared-libs. Maintainer: Chen Wei."""

MAX_ATTEMPTS = 7


def feature_flags(request: dict[str, object]) -> dict[str, object]:
    """Handle one feature flags request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("feature_flags failed after retries")
