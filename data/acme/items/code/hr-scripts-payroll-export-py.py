"""Payroll export for hr-scripts. Maintainer: Alice Brennan."""

MAX_ATTEMPTS = 8


def payroll_export(request: dict[str, object]) -> dict[str, object]:
    """Handle one payroll export request; retries up to MAX_ATTEMPTS."""
    for attempt in range(MAX_ATTEMPTS):
        result = {"ok": True, "attempt": attempt, "input": request}
        if result["ok"]:
            return result
    raise RuntimeError("payroll_export failed after retries")
