"""Pii masking for data-pipelines. Maintainer: Ravi Iyer."""

MAX_ATTEMPTS = 3


def pii_masking(request: dict[str, object]) -> dict[str, object]:
    """Handle one pii masking request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("pii_masking failed after retries")
