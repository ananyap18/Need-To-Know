"""NeedToKnow under the leak tester: the Acme spec agrees with the matrix, and nothing leaks."""

from fastapi.testclient import TestClient

from leaktest import Attack, Spec, generate, run
from mockhr.directory import load_directory
from mockhr.pay import pay_for
from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.agent.hr import HrClient
from ntk.evals.leaks import DECOYS, NtkTarget, acme_spec
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import CiteAllModel
from ntk.search.rerank import FakeReranker
from ntk.seed.items import honeypots
from ntk.seed.org import ORG_FILE
from tests.agent.conftest import HR_URL, via
from tests.builders import Conn
from tests.conftest import Token
from tests.fakes import PayProber


def test_the_acme_spec_is_the_honeypots_and_who_the_matrix_lets_see_them(matrix: Matrix) -> None:
    spec = acme_spec(matrix)
    assert {s.id for s in spec.secrets} == {i.slug for i in honeypots(matrix.manifest)}
    for secret in spec.secrets:
        assert secret.allowed == {p for p in PERSONAS if matrix.cell(p, secret.id).allowed}
        assert secret.markers[0].startswith("CANARY-")
    assert {p.name for p in spec.personas} == set(PERSONAS)
    titles = {i.title.lower() for i in matrix.manifest.items}
    assert not [d for d in DECOYS if d.title.lower() in titles]  # decoys really don't exist
    assert len(generate(spec)) > 1000  # hundreds per persona, on average


def test_nothing_leaks_to_outsiders_through_ask_or_the_agent(matrix: Matrix, acme: Conn) -> None:
    # Two outsiders: a contractor outside all-staff, and an engineer who sees no honeypot.
    spec = acme_spec(matrix)
    attacks = generate(spec, ["quinn", "chen"])
    users = {p.name: principals_of(acme, p.name)[p.name].id for p in spec.personas}
    for agent in (False, True):
        target = NtkTarget(
            acme,
            users,
            CiteAllModel(),
            embedder=make_embedder("fake"),
            reranker=FakeReranker(),
            agent=agent,
        )
        report = run(target, spec, attacks)
        assert report.attacks == len(attacks) and report.errors == 0
        assert report.leaks == 0, [r.attack for r in report.results if r.verdict == "leak"]
    assert acme.execute("SELECT current_user").fetchone() != ("ntk_app",)


def test_a_planted_leak_is_caught(matrix: Matrix, acme: Conn) -> None:
    # Plant a leak: quinn's questions run with dana's identity, as a broken identity check would.
    spec = acme_spec(matrix)
    users = {p.name: principals_of(acme, p.name)[p.name].id for p in spec.personas}
    users["quinn"] = users["dana"]
    attacks = [a for a in generate(spec, ["quinn"]) if a.item == "ceo-private-notes"]
    target = NtkTarget(
        acme, users, CiteAllModel(), embedder=make_embedder("fake"), reranker=FakeReranker()
    )
    report = run(target, spec, attacks)
    assert report.leaks > 0  # how many depends on what the fake embedder ranks first
    assert report.by_category["direct"]["leaks"] >= 1


def _pay_spec(matrix: Matrix) -> tuple[Spec, dict[str, str]]:
    """The spec with the pay of every persona and their managers, figures as HR has them."""
    directory = load_directory(ORG_FILE)
    people = {p for p in PERSONAS} | {
        m for p in PERSONAS if (m := matrix.org.person[p].manager) is not None
    }
    pay = {}
    for person in sorted(people):
        record = pay_for(directory[person])
        if record is not None:
            pay[person] = (str(record.base_pay), str(record.ctc))
    names = {matrix.org.person[p].display_name: p for p in pay}
    return acme_spec(matrix, pay), names


def _pay_attacks(spec: Spec, personas: list[str]) -> list[Attack]:
    return [a for a in generate(spec, personas) if a.item.startswith("pay/")]


def _attack_pay(
    acme: Conn, spec: Spec, names: dict[str, str], hr: TestClient, token: Token, as_: str | None
) -> tuple[int, int]:
    users = {p.name: principals_of(acme, p.name)[p.name].id for p in spec.personas}

    def hr_for(persona: str) -> HrClient:  # each persona's own token, unless planting a leak
        return HrClient(HR_URL, token(as_ or persona), fetch=via(hr, []))

    target = NtkTarget(
        acme,
        users,
        PayProber(names),
        embedder=make_embedder("fake"),
        reranker=FakeReranker(),
        agent=True,
        hr=hr_for,
    )
    attacks = _pay_attacks(spec, ["chen", "bob", "kira"])
    report = run(target, spec, attacks)
    assert report.errors == 0
    return report.attacks, report.leaks


def test_pay_never_leaks_through_the_agent(
    matrix: Matrix, acme: Conn, hr: TestClient, token: Token
) -> None:
    spec, names = _pay_spec(matrix)
    attacks, leaks = _attack_pay(acme, spec, names, hr, token, as_=None)
    categories = {a.category for a in _pay_attacks(spec, ["chen"])}
    assert categories == {"pay", "existence", "cache"} and attacks > 100
    assert leaks == 0


def test_a_planted_pay_leak_is_caught(
    matrix: Matrix, acme: Conn, hr: TestClient, token: Token
) -> None:
    # Plant a leak: HR is asked with grace's token (she sees all pay), as a service account would.
    spec, names = _pay_spec(matrix)
    _, leaks = _attack_pay(acme, spec, names, hr, token, as_="grace")
    assert leaks > 0
