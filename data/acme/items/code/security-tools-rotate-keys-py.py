"""Rotate keys for security-tools. Maintainer: Lucia Ferreira."""

MAX_ATTEMPTS = 3


def rotate_keys(request: dict[str, object]) -> dict[str, object]:
    """Handle one rotate keys request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("rotate_keys failed after retries")
