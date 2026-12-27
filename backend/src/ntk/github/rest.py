"""Build an org snapshot from GitHub's REST API responses.

`snapshot(login, get)` asks `get` for each path it needs, as `/orgs/{org}/...` and
`/repos/{org}/{repo}/...` with their query strings, and expects GitHub's JSON back, every page
joined into one list. `get` raises `NotFound` for a 404 (a repository with no README).

The GitHub client (with the writer) answers from the API; `fixture()` answers from a recorded file
such as `data/github/acme-labs.json`, so tests and the seed need no account or network.

GitHub's team members list includes the members of child teams. The snapshot keeps them as
they come: the mapping makes a child team a member of its parent, so listing them twice gives
the same access.
"""

import base64
import binascii
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ntk.github.snapshot import Issue, Org, Repo, Team

Get = Callable[[str], Any]


class NotFound(LookupError):
    """GitHub answered 404."""


def _logins(users: Any) -> tuple[str, ...]:
    return tuple(u["login"] for u in users)


def _readme(get: Get, path: str) -> str | None:
    try:
        file = get(path)
    except NotFound:
        return None
    if file.get("encoding") != "base64":
        raise ValueError(f"{path}: unexpected encoding {file.get('encoding')!r}")
    try:
        return base64.b64decode(file["content"]).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as err:
        raise ValueError(f"{path}: README isn't base64-encoded UTF-8") from err


def _issues(raw: Any) -> tuple[Issue, ...]:
    # The issues list includes pull requests; they carry a "pull_request" key.
    return tuple(
        Issue(number=i["number"], title=i["title"], body=i.get("body") or "", state=i["state"])
        for i in raw
        if "pull_request" not in i
    )


def snapshot(login: str, get: Get) -> Org:
    org = f"/orgs/{login}"
    info = get(org)
    teams = get(f"{org}/teams")
    granted: dict[str, list[str]] = {}
    for t in teams:
        for r in get(f"{org}/teams/{t['slug']}/repos"):
            granted.setdefault(r["name"], []).append(t["slug"])
    repos = []
    for r in get(f"{org}/repos?type=all"):
        at = f"/repos/{login}/{r['name']}"
        repos.append(
            Repo(
                name=r["name"],
                visibility=r["visibility"],
                teams=tuple(granted.get(r["name"], ())),
                collaborators=_logins(get(f"{at}/collaborators?affiliation=direct")),
                readme=_readme(get, f"{at}/readme"),
                issues=_issues(get(f"{at}/issues?state=all")),
            )
        )
    return Org(
        login=info["login"],
        owners=_logins(get(f"{org}/members?role=admin")),
        members=_logins(get(f"{org}/members")),
        base_permission=info["default_repository_permission"],
        teams=tuple(
            Team(
                slug=t["slug"],
                name=t["name"],
                parent=(t.get("parent") or {}).get("slug"),
                members=_logins(get(f"{org}/teams/{t['slug']}/members")),
            )
            for t in teams
        ),
        repos=tuple(repos),
    )


def fixture(path: Path) -> Get:
    """A `get` that answers from a recorded file: {"responses": {path: body}}."""
    responses = json.loads(path.read_text())["responses"]

    def get(p: str) -> Any:
        if p not in responses:
            raise NotFound(p)
        return responses[p]

    return get


RECORDED_ORG = "acme-labs"  # the recorded org the Acme seed syncs


def recorded_dir() -> Path:
    from ntk.seed.org import REPO_ROOT

    return REPO_ROOT / "data" / "github"


def recorded_org(login: str = RECORDED_ORG) -> Org:
    return snapshot(login, fixture(recorded_dir() / f"{login}.json"))
