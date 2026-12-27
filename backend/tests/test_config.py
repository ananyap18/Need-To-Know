"""Settings that guard where users' tokens and traces may go."""

import pytest
from pydantic import ValidationError

from ntk.config import Settings


@pytest.mark.parametrize(
    "url",
    [
        "https://hr.acme.example",
        "http://localhost:8100",
        "http://127.0.0.1:8100/",
        "http://[::1]:8100",
    ],
)
@pytest.mark.parametrize("field", ["hr_base_url", "ntk_trace_endpoint", "github_api_url"])
def test_hr_and_traces_go_over_https_or_to_this_machine(url: str, field: str) -> None:
    assert getattr(Settings.model_validate({field: url}), field) == url.rstrip("/")


@pytest.mark.parametrize(
    "url", ["http://hr.acme.example", "http://localhost.evil.example", "ftp://localhost", "hr:8100"]
)
@pytest.mark.parametrize("field", ["hr_base_url", "ntk_trace_endpoint", "github_api_url"])
def test_nothing_goes_elsewhere_in_the_clear(url: str, field: str) -> None:
    with pytest.raises(ValidationError, match=f"{field}[\\s\\S]*https"):
        Settings.model_validate({field: url})
