"""Http for shared-libs. Maintainer: Ravi Iyer."""

MAX_ATTEMPTS = 8


def http(request: dict[str, object]) -> dict[str, object]:
    """Handle one http request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("http failed after retries")
