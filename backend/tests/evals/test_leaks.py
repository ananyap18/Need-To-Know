"""NeedToKnow under the leak tester: the Acme spec agrees with the matrix, and nothing leaks."""

from leaktest import generate, run
from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.evals.leaks import DECOYS, NtkTarget, acme_spec
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import CiteAllModel
from ntk.search.rerank import FakeReranker
from ntk.seed.items import honeypots
from tests.builders import Conn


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
