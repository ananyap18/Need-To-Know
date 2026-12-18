"""Leaked keys for security-tools. Maintainer: Lucia Ferreira."""

MAX_ATTEMPTS = 6


def leaked_keys(request: dict[str, object]) -> dict[str, object]:
    """Handle one leaked keys request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("leaked_keys failed after retries")
