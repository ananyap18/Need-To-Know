"""Read an org from GitHub's REST API: the `get` that `ntk.github.rest.snapshot` asks.

Standard library only. Every list is fetched in pages of 100, following the `Link: rel="next"`
header, and the pages come back joined. The token goes only to the configured API host: the
client follows no redirects and refuses a next page on another host or scheme. Errors name the
path and status, never the token or a response body.
"""

import json
import re
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ntk.github.rest import NotFound

PAGE = 100
MAX_PAGES = 1000  # 100,000 entries: more means a server sending the same page again
TIMEOUT = 30  # seconds per request
NEXT = re.compile(r'<([^>]+)>\s*;\s*rel="next"')


class GitHubError(RuntimeError):
    """GitHub refused or failed a request."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a redirect becomes an HTTPError, so the token never follows one


class Client:
    def __init__(self, token: str, base: str = "https://api.github.com") -> None:
        if not token:
            raise GitHubError("no GitHub token: set GITHUB_TOKEN")
        self._token = token
        self._base = urlsplit(base.rstrip("/"))
        self._open = urllib.request.build_opener(_NoRedirects).open

    def __repr__(self) -> str:
        return f"Client(base={urlunsplit(self._base)!r})"  # never the token

    def _url(self, path: str) -> str:
        if not path.startswith("/") or "//" in path:
            raise ValueError(f"not an API path: {path!r}")
        route, _, query = path.partition("?")
        params = dict(parse_qsl(query)) | {"per_page": str(PAGE)}
        b = self._base
        return urlunsplit((b.scheme, b.netloc, b.path + route, urlencode(params), ""))

    def _fetch(self, url: str, path: str) -> tuple[Any, str | None]:
        request = urllib.request.Request(  # noqa: S310 (the scheme is checked by config)
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "needtoknow-github-sync",
            },
        )
        try:
            with self._open(request, timeout=TIMEOUT) as response:
                body = json.load(response)
                link = response.headers.get("Link") or ""
        except urllib.error.HTTPError as err:
            err.close()
            if err.code == 404:
                raise NotFound(path) from None
            limited = err.headers.get("x-ratelimit-remaining") == "0"
            reason = " (rate limit reached)" if limited else ""
            raise GitHubError(f"GitHub answered {err.code} for {path}{reason}") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            raise GitHubError(f"couldn't read {path} from GitHub: {type(err).__name__}") from None
        found = NEXT.search(link)
        return body, found.group(1) if found else None

    def get(self, path: str) -> Any:
        body, nxt = self._fetch(self._url(path), path)
        if not isinstance(body, list):
            return body
        pages = list(body)
        for _ in range(MAX_PAGES):
            if not nxt:
                return pages
            at = urlsplit(nxt)
            if (at.scheme, at.netloc) != (self._base.scheme, self._base.netloc):
                raise GitHubError(f"GitHub's next page for {path} is on another host")
            more, nxt = self._fetch(nxt, path)
            if not isinstance(more, list):
                raise GitHubError(f"GitHub's next page for {path} isn't a list")
            pages += more
        raise GitHubError(f"more than {MAX_PAGES} pages for {path}")
