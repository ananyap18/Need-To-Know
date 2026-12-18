"""Access review for security-tools. Maintainer: Lucia Ferreira."""

MAX_ATTEMPTS = 7


def access_review(request: dict[str, object]) -> dict[str, object]:
    """Handle one access review request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("access_review failed after retries")
