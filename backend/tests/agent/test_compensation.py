"""`get_compensation`: pay from HR, asked live with the user's own token, never more.

The HR side is the real mock HR app (in-process, trusting the test signing key), so these
tests check the tool against HR's actual rules and the permission matrix.
"""

from collections.abc import Callable, Mapping
from typing import Any
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from ntk.acl.matrix import PERSONAS, Matrix, pay_item
from ntk.agent.hr import HrClient, HrUnavailable
from ntk.agent.tools import NO_PAY, TOOLS, ToolContext, call_tool
from ntk.ingest.embedding import make_embedder
from tests.agent.conftest import HR_URL, Calls, via
from tests.builders import Conn
from tests.conftest import Token


@pytest.fixture
def pay_of(db: Conn, hr: TestClient, token: Token) -> Callable[..., Any]:
    """`pay_of(viewer, employee)`: the tool's reply when `viewer` asks for `employee`'s pay.

    `calls=` collects the HR requests; `fetch=` replaces HR; `access=` replaces the token.
    """

    def ask(
        viewer: str,
        employee: str,
        *,
        calls: Calls | None = None,
        fetch: Callable[[str, Mapping[str, str]], tuple[int, bytes]] | None = None,
        access: str | None = None,
        username: str | None = None,
    ) -> Any:
        client = HrClient(
            HR_URL,
            access if access is not None else token(viewer),
            fetch or via(hr, calls if calls is not None else []),
        )
        ctx = ToolContext(db, uuid4(), make_embedder("fake"), hr=client, username=username)
        return call_tool(ctx, "get_compensation", {"employee": employee})

    return ask


@pytest.mark.parametrize("viewer", sorted(PERSONAS))
def test_every_pay_lookup_matches_the_matrix(
    pay_of: Callable[..., Any], matrix: Matrix, viewer: str
) -> None:
    """Covers asking for your own, your manager's, a peer's and your reports' pay."""
    nobody = pay_of(viewer, "no-such-person")
    assert nobody == NO_PAY
    for subject in matrix.org.people:
        reply = pay_of(viewer, subject.name)
        if matrix.cell(viewer, pay_item(subject.name)).allowed:
            assert reply["pay"]["employee"] == subject.name, (viewer, subject.name)
        else:
            assert reply == nobody, (viewer, subject.name)  # denied looks like missing


@pytest.mark.parametrize("viewer", sorted(PERSONAS))
def test_me_is_the_signed_in_person_and_nobody_else(
    pay_of: Callable[..., Any], matrix: Matrix, viewer: str
) -> None:
    """A model can't know the asker's username, so "me" stands for it: the same answer as
    asking by name, from the token's owner only."""
    calls: Calls = []
    mine = pay_of(viewer, "me", username=viewer, calls=calls)
    assert mine == pay_of(viewer, viewer, username=viewer)
    if matrix.cell(viewer, pay_item(viewer)).allowed:
        assert mine["pay"]["employee"] == viewer
    assert [url.rsplit("/", 1)[-1] for url, _ in calls] == [viewer]


def test_me_without_a_signed_in_name_finds_nothing(pay_of: Callable[..., Any]) -> None:
    assert pay_of("bob", "me") == NO_PAY  # no username: HR has nobody called "me"


def test_hr_is_asked_with_the_users_own_token_every_time(pay_of: Callable[..., Any]) -> None:
    calls: Calls = []
    first = pay_of("bob", "bob", calls=calls)
    second = pay_of("bob", "bob", calls=calls)
    assert first == second and "pay" in first
    assert len(calls) == 2  # never cached
    for url, headers in calls:
        assert url == f"{HR_URL}/pay/bob"
        access = headers["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(access, options={"verify_signature": False})
        assert claims["preferred_username"] == "bob"  # bob's own token, no service account


def test_the_token_is_the_one_the_tool_was_given_and_never_shown(
    pay_of: Callable[..., Any], token: Token
) -> None:
    access = token("bob")
    calls: Calls = []
    pay_of("bob", "bob", calls=calls, access=access)
    assert calls[0][1]["Authorization"] == f"Bearer {access}"
    client = HrClient(HR_URL, access)
    assert access not in repr(client)
    ctx = ToolContext(None, uuid4(), make_embedder("fake"), hr=client)  # type: ignore[arg-type]
    assert access not in repr(ctx)


def test_an_expired_or_foreign_token_asks_the_user_to_sign_in(
    pay_of: Callable[..., Any], token: Token
) -> None:
    expired = token("bob", exp=1)
    assert pay_of("bob", "bob", access=expired)["error"] == "signin"
    assert pay_of("bob", "bob", access=token("bob", aud="other"))["error"] == "signin"


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url, headers: (500, b"boom"),
        lambda url, headers: (200, b"<html>"),
        lambda url, headers: (200, b"[]"),
        lambda url, headers: (302, b""),
    ],
)
def test_hr_errors_are_unavailable_and_never_show_the_token(
    pay_of: Callable[..., Any], token: Token, fetch: Any
) -> None:
    access = token("bob")
    reply = pay_of("bob", "bob", fetch=fetch, access=access)
    assert reply["error"] == "unavailable" and access not in str(reply)


def test_unreachable_hr_is_unavailable(pay_of: Callable[..., Any]) -> None:
    def down(url: str, headers: Mapping[str, str]) -> tuple[int, bytes]:
        raise HrUnavailable("can't reach HR")

    assert pay_of("bob", "bob", fetch=down)["error"] == "unavailable"


def test_without_hr_the_tool_says_so(db: Conn) -> None:
    ctx = ToolContext(db, uuid4(), make_embedder("fake"))
    assert call_tool(ctx, "get_compensation", {"employee": "bob"})["error"] == "unavailable"


@pytest.mark.parametrize("employee", ["../admin", "bob/../alice", "bob?all=1", "Bob", ""])
def test_odd_names_never_reach_hr(pay_of: Callable[..., Any], employee: str) -> None:
    calls: Calls = []
    assert pay_of("alice", employee, calls=calls)["error"] == "invalid_arguments"
    assert calls == []


def test_only_pay_is_private() -> None:
    """Private results are never cached, remembered or audited (the agent loop's rule)."""
    assert {name for name, tool in TOOLS.items() if tool.private} == {"get_compensation"}
