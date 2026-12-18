"""The mock HR service gives every person exactly the pay records the matrix allows."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from ntk.acl.matrix import PAY_PREFIX, Matrix, pay_item
from tests.mockhr.conftest import Token


def test_every_pay_lookup_matches_the_matrix(hr: TestClient, token: Token, matrix: Matrix) -> None:
    for viewer in matrix.org.people:
        headers = {"Authorization": f"Bearer {token(viewer.name)}"}
        for subject in matrix.org.people:
            allowed = matrix.cell(viewer.name, pay_item(subject.name)).allowed
            status = hr.get(f"/pay/{subject.name}", headers=headers).status_code
            assert status == (200 if allowed else 404), (viewer.name, subject.name)


def test_every_pay_listing_matches_the_matrix(
    pay_seen_by: Callable[[str], set[str]], matrix: Matrix
) -> None:
    for person in matrix.org.people:
        expected = {i.removeprefix(PAY_PREFIX) for i in matrix.allowed(person.name, ["pay"])}
        assert pay_seen_by(person.name) == expected, person.name
