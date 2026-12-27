"""The GitHub client, against a local server that answers like GitHub: recorded responses,
two entries a page, and a few ways a server can misbehave."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar
from urllib.parse import parse_qsl, urlencode, urlsplit

import pytest

from ntk.github.client import Client, GitHubError
from ntk.github.rest import NotFound, fixture, snapshot
from ntk.seed.org import REPO_ROOT

RECORDED = REPO_ROOT / "data" / "github" / "acme-labs.json"
RESPONSES: dict[str, Any] = json.loads(RECORDED.read_text())["responses"]
TOKEN = "test-token-not-a-secret"  # noqa: S105
SIZE = 2  # entries per page


class GitHub(BaseHTTPRequestHandler):
    auth: ClassVar[list[str | None]] = []
    elsewhere = ""  # base URL of a second server, for redirects and foreign next pages

    def _send(self, code: int, body: Any, headers: dict[str, str] | None = None) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json", **(headers or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        GitHub.auth.append(self.headers.get("Authorization"))
        url = urlsplit(self.path)
        params = dict(parse_qsl(url.query))
        page = int(params.pop("page", "1"))
        params.pop("per_page", None)
        key = url.path + (f"?{urlencode(params)}" if params else "")
        if url.path == "/redirect":
            return self._send(302, {}, {"Location": f"{GitHub.elsewhere}/orgs/acme-labs"})
        if url.path == "/limited":
            return self._send(
                403, {"message": "API rate limit exceeded"}, {"x-ratelimit-remaining": "0"}
            )
        if url.path == "/foreign-next":
            return self._send(200, [1], {"Link": f'<{GitHub.elsewhere}/x?page=2>; rel="next"'})
        if url.path == "/forever":
            again = f'<http://{self.headers["Host"]}/forever>; rel="next"'
            return self._send(200, [1], {"Link": again})
        if key not in RESPONSES:
            return self._send(404, {"message": "Not Found"})
        body = RESPONSES[key]
        if not isinstance(body, list):
            return self._send(200, body)
        chunk = body[(page - 1) * SIZE : page * SIZE]
        headers = {}
        if page * SIZE < len(body):
            nxt = urlencode({**params, "page": page + 1})
            headers["Link"] = f'<http://{self.headers["Host"]}{url.path}?{nxt}>; rel="next"'
        return self._send(200, chunk, headers)

    def log_message(self, *args: object) -> None:
        pass


def _serve() -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), GitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def api() -> Iterator[Client]:
    main, base = _serve()
    other, GitHub.elsewhere = _serve()
    GitHub.auth.clear()
    yield Client(TOKEN, base)
    for s in (main, other):
        s.shutdown()
        s.server_close()


def test_the_api_gives_the_same_snapshot_as_the_recording(api: Client) -> None:
    assert snapshot("acme-labs", api.get) == snapshot("acme-labs", fixture(RECORDED))
    assert GitHub.auth and set(GitHub.auth) == {f"Bearer {TOKEN}"}


def test_lists_are_joined_across_pages(api: Client) -> None:
    members = api.get("/orgs/acme-labs/members")
    assert len(members) == 7 > SIZE
    assert members == RESPONSES["/orgs/acme-labs/members"]


def test_a_404_is_not_found(api: Client) -> None:
    with pytest.raises(NotFound):
        api.get("/repos/acme-labs/nope/readme")


def test_redirects_are_not_followed(api: Client) -> None:
    with pytest.raises(GitHubError, match="302"):
        api.get("/redirect")
    assert len(GitHub.auth) == 1  # the second server never saw the token


def test_a_next_page_on_another_host_is_refused(api: Client) -> None:
    with pytest.raises(GitHubError, match="another host"):
        api.get("/foreign-next")
    assert len(GitHub.auth) == 1


def test_endless_pages_stop(api: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("ntk.github.client.MAX_PAGES", 3)
    with pytest.raises(GitHubError, match="more than 3 pages"):
        api.get("/forever")


def test_errors_never_carry_the_token(api: Client) -> None:
    with pytest.raises(GitHubError) as err:
        api.get("/limited")
    assert "rate limit" in str(err.value)
    assert TOKEN not in str(err.value) and TOKEN not in repr(api)


@pytest.mark.parametrize("path", ["orgs/x", "//evil.example/orgs/x", "/a//b"])
def test_only_api_paths_are_asked_for(api: Client, path: str) -> None:
    with pytest.raises(ValueError, match="not an API path"):
        api.get(path)


def test_a_missing_token_is_refused() -> None:
    with pytest.raises(GitHubError, match="GITHUB_TOKEN"):
        Client("")
