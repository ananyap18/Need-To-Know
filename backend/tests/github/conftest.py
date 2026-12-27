"""GitHub test fixtures: the people the recorded accounts file links."""

from uuid import UUID

import pytest

from ntk.github.sync import link_accounts
from tests.builders import Conn, add_member, make_group, make_user
from tests.github.access import ACCOUNTS


@pytest.fixture
def people(db: Conn) -> dict[str, UUID]:
    """Everyone the accounts file links, plus someone with no GitHub account: all current staff
    (in a Keycloak group)."""
    ids = {name: make_user(db, name) for name in [*ACCOUNTS.values(), "nadia"]}
    staff = make_group(db, "current-staff")
    for user in ids.values():
        add_member(db, staff, user)
    link_accounts(db, ACCOUNTS)
    return ids
