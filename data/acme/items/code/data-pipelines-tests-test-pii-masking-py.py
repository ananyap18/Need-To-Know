"""Test pii masking for data-pipelines. Maintainer: Pia Schneider."""

MAX_ATTEMPTS = 3


def test_pii_masking(request: dict[str, object]) -> dict[str, object]:
    """Handle one test pii masking request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("test_pii_masking failed after retries")
