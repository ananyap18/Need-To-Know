"""Settings that guard where users' tokens may go."""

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
def test_hr_is_reached_over_https_or_on_this_machine(url: str) -> None:
    assert Settings(hr_base_url=url).hr_base_url == url.rstrip("/")


@pytest.mark.parametrize(
    "url", ["http://hr.acme.example", "http://localhost.evil.example", "ftp://localhost", "hr:8100"]
)
def test_a_token_never_goes_to_hr_in_the_clear(url: str) -> None:
    with pytest.raises(ValidationError, match="HR_BASE_URL"):
        Settings(hr_base_url=url)
