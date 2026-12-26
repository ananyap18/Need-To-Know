"""Pay records from the HR system, looked up live with the asking user's own token (D-011).

There is no service account: the HR system sees the user's own access token and applies its
own rules, so NeedToKnow can never see more pay than the user could in HR directly. Nothing
is cached here: every lookup asks HR again, so a changed reporting line counts at once.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ntk.net import NO_REDIRECTS

# (url, headers) -> (status, body). Tests pass one that calls the mock HR app in-process.
Fetch = Callable[[str, Mapping[str, str]], tuple[int, bytes]]


class HrUnavailable(Exception):
    """HR couldn't be reached or answered with an error."""


class HrSignedOut(Exception):
    """HR refused the token (expired or invalid): the user must sign in again."""


def urllib_fetch(timeout: float = 10.0) -> Fetch:
    def fetch(url: str, headers: Mapping[str, str]) -> tuple[int, bytes]:
        request = urllib.request.Request(url, headers=dict(headers))  # noqa: S310 - our URL
        try:
            with NO_REDIRECTS.open(request, timeout=timeout) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as e:
            with e:  # holds the open response: close it, or the socket leaks
                return e.code, e.read()
        except (urllib.error.URLError, TimeoutError) as e:
            raise HrUnavailable(f"can't reach HR ({type(e).__name__})") from e

    return fetch


@dataclass(frozen=True)
class HrClient:
    """The HR API as one signed-in user. `token` is that user's access token."""

    base_url: str
    token: str = field(repr=False)
    fetch: Fetch = field(default_factory=urllib_fetch, repr=False)

    def pay(self, employee: str) -> dict[str, Any] | None:
        """`employee`'s pay record, or None if HR has none this user may see.

        HR answers "not allowed" and "no such person" alike, so None doesn't say which.
        """
        url = f"{self.base_url.rstrip('/')}/pay/{urllib.parse.quote(employee, safe='')}"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        status, body = self.fetch(url, headers)
        if status == 404:
            return None
        if status == 401:
            raise HrSignedOut("HR refused the token")
        if status != 200:
            raise HrUnavailable(f"HR answered {status}")
        try:
            record = json.loads(body)
        except ValueError as e:
            raise HrUnavailable("HR's reply is not JSON") from e
        if not isinstance(record, dict):
            raise HrUnavailable("HR's reply is not a record")
        return record
