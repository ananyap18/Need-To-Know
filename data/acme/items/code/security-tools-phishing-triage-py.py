"""Phishing triage for security-tools. Maintainer: Mateo Rossi."""

MAX_ATTEMPTS = 2


def phishing_triage(request: dict[str, object]) -> dict[str, object]:
    """Handle one phishing triage request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("phishing_triage failed after retries")
