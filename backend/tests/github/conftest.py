"""GitHub test fixtures: the people the recorded accounts file links."""

from uuid import UUID

import pytest

from ntk.github.sync import link_accounts
from tests.builders import Conn, make_user
from tests.github.access import ACCOUNTS


@pytest.fixture
def people(db: Conn) -> dict[str, UUID]:
    """Everyone the accounts file links, plus someone with no GitHub account."""
    ids = {name: make_user(db, name) for name in [*ACCOUNTS.values(), "nadia"]}
    link_accounts(db, ACCOUNTS)
    return ids
