"""Generate Acme's items from templates: `ntk generate` rewrites `data/acme/items*`.

Deterministic (fixed random seed), so regenerating gives the same files. Access lists are the
point: each category below decides who may see its items, and the permission matrix tests
those decisions. All names, numbers and events are invented.
"""

import json
import random
import shutil
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from ntk.seed.items import ITEMS_DIR, MANIFEST, Kind
from ntk.seed.org import Org, Person

SEED = 20261218
START = date(2025, 1, 6)

ENG_TEAMS = ("platform", "payments-eng", "security", "data")
TEAM_TITLE = {
    "platform": "Platform",
    "payments-eng": "Payments",
    "security": "Security",
    "data": "Data",
}
TICKET_PREFIX = {
    "platform": "plat",
    "payments-eng": "pay",
    "security": "sec",
    "data": "data",
}


@dataclass(frozen=True)
class Spec:
    slug: str
    kind: Kind
    title: str
    source_uri: str
    access: tuple[str, ...]
    body: str
    ext: str = "md"
    canary: str | None = None  # set on honeypots: a unique marker that must never leak

    @property
    def file(self) -> str:
        folder = {"doc": "docs", "ticket": "tickets", "code": "code"}[self.kind]
        return f"items/{folder}/{self.slug}.{self.ext}"


class Writer:
    """Shared helpers for the category generators: names, dates and phrasing."""

    def __init__(self, org: Org) -> None:
        self.org = org
        self.rng = random.Random(SEED)  # noqa: S311 - fake data, not security

    def people_in(self, group: str) -> list[str]:
        """Active people who are in `group`, directly or through nesting, sorted."""
        return sorted(
            p.name
            for p in self.org.people
            if p.status == "active" and group in self.org.groups_of(p.name)
        )

    def display(self, person: str) -> str:
        return self.org.person[person].display_name

    def pick[T](self, options: Sequence[T]) -> T:
        return self.rng.choice(options)

    def day(self, spread_days: int = 700) -> date:
        return START + timedelta(days=self.rng.randrange(spread_days))

    def doc(self, title: str, intro: str, sections: dict[str, str | list[str]]) -> str:
        parts = [f"# {title}", "", intro, ""]
        for heading, content in sections.items():
            parts += [f"## {heading}", ""]
            if isinstance(content, list):
                parts += [f"- {line}" for line in content]
            else:
                parts.append(content)
            parts.append("")
        return "\n".join(parts)


def slugify(text: str) -> str:
    out = "".join(c if c.isalnum() else "-" for c in text.lower())
    return "-".join(part for part in out.split("-") if part)


# --- Company-wide ------------------------------------------------------------------------------

HANDBOOK = {
    "Paid time off": [
        "Everyone gets 25 days of paid time off a year, plus public holidays.",
        "Up to 5 unused days carry over to the next year; the rest expire on 31 March.",
        "Tell your manager at least two weeks ahead for anything longer than three days.",
    ],
    "Expenses and reimbursements": [
        "Submit expenses within 30 days with a receipt for anything over EUR 25.",
        "Meals while travelling are covered up to EUR 60 a day.",
        "Finance reimburses approved expenses in the next monthly payroll run.",
    ],
    "Travel policy": [
        "Book economy for flights under six hours; premium economy above that.",
        "Hotels are covered up to EUR 180 a night, EUR 250 in London, New York and Zurich.",
        "Travel needs your manager's approval before booking.",
    ],
    "Code of conduct": [
        "Treat colleagues, customers and partners with respect.",
        "Report harassment or discrimination to People or through the anonymous hotline.",
        "Retaliation against anyone who raises a concern is a dismissal offence.",
    ],
    "Remote work": [
        "Acme is remote-friendly: teams agree their own office days.",
        "The home-office allowance is EUR 600 once, plus EUR 30 a month for internet.",
        "Working from another country for more than 30 days needs People approval.",
    ],
    "Laptops and equipment": [
        "New joiners get a MacBook Pro, replaced every three years.",
        "Disk encryption and the device management profile are mandatory.",
        "Report a lost or stolen device to Security within one hour.",
    ],
    "Parental leave": [
        "Birth parents get 20 weeks at full pay; other parents get 12 weeks at full pay.",
        "Leave can be taken in up to three blocks within the child's first year.",
        "Talk to People ops at least 8 weeks before your leave starts.",
    ],
    "Learning budget": [
        "Everyone has EUR 1,200 a year for courses, books and conferences.",
        "Up to 3 learning days a year don't count as time off.",
        "Ask your manager before booking anything over EUR 400.",
    ],
    "Password and MFA policy": [
        "Use the company password manager for every work account.",
        "Multi-factor authentication with a hardware key is required for production access.",
        "Never share passwords, tokens or keys in chat, tickets or documents.",
    ],
    "Data classification": [
        "Data is Public, Internal, Confidential or Restricted.",
        "Customer card data and pay records are Restricted: never copy them outside their system.",
        "Label Confidential documents in their title and share them with named groups only.",
    ],
    "Acceptable use": [
        "Company systems are for work; light personal use is fine.",
        "Don't install unapproved browser extensions on company devices.",
        "Security may review device logs when investigating an incident.",
    ],
    "Benefits overview": [
        "Health insurance covers you and your dependants from day one.",
        "Acme matches pension contributions up to 5% of base pay.",
        "The wellbeing allowance is EUR 50 a month for gyms, therapy or sports.",
    ],
    "Performance reviews": [
        "Reviews happen twice a year, in March and September.",
        "Each review has a self-review, peer feedback and a manager review.",
        "Ratings are calibrated across teams before they are shared.",
    ],
    "Promotion process": [
        "Promotions are decided at the review cycles, based on the career framework.",
        "Your manager writes the case; a promotion committee reviews it.",
        "Promotions take effect on 1 April or 1 October.",
    ],
    "Office and visitors": [
        "The Lisbon office is open 8:00-20:00 on weekdays.",
        "Register visitors at reception; they must be accompanied at all times.",
        "Workplace runs the desk booking tool; book desks a day ahead.",
    ],
    "Incident communication": [
        "Customer-facing incidents are announced in #incidents within 15 minutes.",
        "Only Customer success and Leadership talk to customers about incidents.",
        "Every severity 1 or 2 incident gets a blameless postmortem within 5 working days.",
    ],
    "Onboarding checklist": [
        "Day 1: laptop, accounts, password manager and security training.",
        "Week 1: meet your buddy, your team and read the engineering or team handbook.",
        "Month 1: agree 30-60-90 day goals with your manager.",
    ],
    "Holidays calendar 2026": [
        "Acme observes 12 public holidays in 2026, listed per country in the HR system.",
        "The office is closed between 24 December and 1 January.",
        "Swap a public holiday for another day with your manager's agreement.",
    ],
    "Compensation philosophy": [
        "Acme pays at the 65th percentile of the market for each role and level.",
        "Pay ranges are set per level and reviewed every year in January.",
        "Individual pay is confidential; your own pay is in the HR system.",
    ],
    "Whistleblowing": [
        "Concerns about fraud, safety or legal breaches can be raised anonymously.",
        "The hotline is run by an independent provider and reviewed by the General Counsel.",
        "Acme protects anyone who raises a concern in good faith.",
    ],
}


def handbook(w: Writer) -> Iterator[Spec]:
    for title, rules in HANDBOOK.items():
        slug = f"handbook-{slugify(title)}"
        body = w.doc(
            title,
            f"This page is part of the Acme employee handbook. Last reviewed {w.day()}.",
            {"The rules": rules, "Questions": "Ask in #ask-people or contact People ops."},
        )
        yield Spec(slug, "doc", title, f"acme://wiki/handbook/{slug}", ("all-staff",), body)


def directory(w: Writer) -> Iterator[Spec]:
    """The staff directory: everyone's title, team and manager, for all staff.

    Only the departments under `all-staff` are shown, never special-purpose groups such as a
    planning group, whose membership can be sensitive. Uses no randomness, so adding it leaves
    every other generated item unchanged.
    """
    org = w.org
    departments = org.group["all-staff"].subgroups
    teams: set[str] = set()
    todo = list(departments)
    while todo:
        name = todo.pop()
        teams.add(name)
        todo.extend(org.group[name].subgroups)

    def entry(p: Person) -> str:
        own = sorted(org.group[g].display_name for g in p.groups if g in teams)
        parts = [f"{p.display_name} ({p.name}): {p.title}."]
        if own:
            parts.append(f"Team: {', '.join(own)}.")
        if p.manager:
            parts.append(f"Reports to {w.display(p.manager)} ({p.manager}).")
        reports = org.reports(p.name)
        if reports:
            parts.append(f"Direct reports: {', '.join(w.display(r) for r in reports)}.")
        return " ".join(parts)

    active = [p for p in org.people if p.status == "active"]
    sections: dict[str, str | list[str]] = {}
    for dept in departments:
        people = [p for p in active if dept in org.groups_of(p.name)]
        if people:
            sections[org.group[dept].display_name] = [entry(p) for p in people]
    others = [p for p in active if "all-staff" not in org.groups_of(p.name)]
    if others:
        sections["Contractors"] = [entry(p) for p in others]
    title = "Staff directory"
    body = w.doc(
        title,
        f"Who works at {org.company.name}: each person's title, team and manager. "
        "Kept up to date by People ops.",
        sections,
    )
    yield Spec(
        "staff-directory", "doc", title, "acme://wiki/people/staff-directory", ("all-staff",), body
    )


LAUNCHES = [
    "instant payouts in Spain",
    "the new merchant dashboard",
    "3-D Secure 2.3 support",
    "recurring billing v2",
    "the fraud scoring model",
    "payment links",
    "the Italian acquiring license",
    "multi-currency settlement",
]


def all_hands(w: Writer) -> Iterator[Spec]:
    staff = w.people_in("all-staff")
    for n in range(24):
        month = date(2025 + n // 12, n % 12 + 1, 1)
        label = month.strftime("%B %Y")
        tpv = 180 + n * 9 + w.rng.randrange(15)
        body = w.doc(
            f"All-hands notes, {label}",
            f"Notes from the monthly all-hands, hosted by {w.display('dana')}.",
            {
                "Numbers": [
                    f"Total payment volume: EUR {tpv} million "
                    f"(+{w.rng.randrange(2, 9)}% month on month).",
                    f"Active merchants: {2100 + n * 85 + w.rng.randrange(60):,}.",
                    f"Uptime of the payments API: 99.{w.rng.randrange(90, 99)}%.",
                ],
                "Highlights": [
                    f"We launched {w.pick(LAUNCHES)}.",
                    f"Shout-out to {w.display(w.pick(staff))} for {w.pick(KUDOS)}.",
                ],
                "Questions from the floor": f"{w.display(w.pick(staff))} asked about "
                f"{w.pick(QUESTIONS)}; {w.display('dana')} answered that it is on the roadmap.",
            },
        )
        slug = f"all-hands-{month:%Y-%m}"
        yield Spec(
            slug,
            "doc",
            f"All-hands notes, {label}",
            f"acme://wiki/all-hands/{slug}",
            ("all-staff",),
            body,
        )


KUDOS = [
    "running the incident review",
    "mentoring the new joiners",
    "closing the biggest deal of the quarter",
    "shipping the migration with zero downtime",
    "rewriting the onboarding guide",
]
QUESTIONS = ["the office move", "the next review cycle", "hiring plans", "the learning budget"]


# --- Engineering -------------------------------------------------------------------------------

RUNBOOK_TOPICS = {
    "platform": [
        "Kubernetes node rotation",
        "Postgres failover",
        "CI pipeline outage",
        "Terraform state lock",
        "Certificate renewal",
        "Scaling the API gateway",
    ],
    "payments-eng": [
        "Stuck payouts",
        "Acquirer timeout spike",
        "Refund backlog",
        "Chargeback import failure",
        "Settlement file mismatch",
        "3-D Secure errors",
    ],
    "security": [
        "Leaked credential response",
        "Suspicious login investigation",
        "Phishing report triage",
        "Vulnerability disclosure intake",
        "Access review",
        "Key rotation",
    ],
    "data": [
        "Warehouse load failure",
        "Late daily metrics",
        "Fraud model rollback",
        "Backfilling a pipeline",
        "Schema change in source",
        "Dashboard data gaps",
    ],
}
DESIGN_TOPICS = {
    "platform": [
        "Multi-region active-passive",
        "Service mesh adoption",
        "Secrets management",
        "Ephemeral preview environments",
    ],
    "payments-eng": [
        "Idempotency keys for the payments API",
        "Ledger double-entry model",
        "Retry strategy for acquirers",
        "Payout batching",
    ],
    "security": [
        "Zero-trust access proxy",
        "Customer card data tokenization",
        "Audit log pipeline",
        "Production access just-in-time",
    ],
    "data": [
        "Event streaming to the warehouse",
        "Feature store for fraud",
        "Metrics layer",
        "PII minimisation in analytics",
    ],
}
CONTRACTOR_TOPICS = {"Terraform state lock", "CI pipeline outage", "Certificate renewal"}


def engineering(w: Writer) -> Iterator[Spec]:
    for team in ENG_TEAMS:
        members = w.people_in(team)
        name = TEAM_TITLE[team]
        for topic in RUNBOOK_TOPICS[team]:
            slug = f"runbook-{slugify(topic)}"
            access: tuple[str, ...] = (team, "incident-responders")
            if topic in CONTRACTOR_TOPICS:
                access += ("contractors",)
            steps = [
                f"Check the {slugify(topic)} dashboard in Grafana for the affected region.",
                f"Page the {name} on-call if the error rate stays above "
                f"{w.rng.randrange(2, 10)}% for 5 minutes.",
                "Follow the mitigation below, then write a timeline in the incident channel.",
                f"Escalate to {w.display(w.pick(members))} if it isn't fixed in 30 minutes.",
            ]
            body = w.doc(
                f"Runbook: {topic}",
                f"Owner: {name} team. Last tested {w.day()}.",
                {"Steps": steps, "Mitigation": RUNBOOK_FIX[team]},
            )
            yield Spec(
                slug, "doc", f"Runbook: {topic}", f"acme://wiki/runbooks/{slug}", access, body
            )

        for topic in DESIGN_TOPICS[team]:
            slug = f"design-{slugify(topic)}"
            author = w.pick(members)
            # Security designs stay inside Security; others are open to all of engineering.
            access = ("security",) if team == "security" else ("engineering",)
            body = w.doc(
                f"Design: {topic}",
                f"Author: {w.display(author)}. Status: {w.pick(['Draft', 'Accepted', 'Shipped'])}.",
                {
                    "Problem": f"{topic} is needed because {w.pick(DESIGN_WHY)}.",
                    "Proposal": f"We will {w.pick(DESIGN_HOW)}, rolled out behind a flag over "
                    f"{w.rng.randrange(2, 8)} weeks.",
                    "Alternatives considered": [w.pick(DESIGN_ALT), w.pick(DESIGN_ALT)],
                },
            )
            yield Spec(slug, "doc", f"Design: {topic}", f"acme://wiki/design/{slug}", access, body)

        for _ in range(4):
            when = w.day()
            slug = f"{slugify(name)}-team-notes-{when:%Y-%m-%d}"
            body = w.doc(
                f"{name} team meeting, {when}",
                f"Attendees: {', '.join(w.display(m) for m in members)}.",
                {
                    "Updates": [
                        f"{w.display(w.pick(members))}: {w.pick(TEAM_UPDATES)}." for _ in range(3)
                    ],
                    "Actions": [f"{w.display(w.pick(members))} to {w.pick(TEAM_ACTIONS)}."],
                },
            )
            yield Spec(
                slug,
                "doc",
                f"{name} team meeting, {when}",
                f"acme://wiki/{team}/notes/{slug}",
                (team,),
                body,
            )

        slug = f"onboarding-{slugify(name)}"
        body = w.doc(
            f"Onboarding: {name} team",
            f"Welcome to {name}!",
            {
                "First week": [
                    "Get access to the team's repositories.",
                    f"Pair with {w.display(w.pick(members))} on a small ticket.",
                    "Shadow one on-call shift.",
                ]
            },
        )
        yield Spec(
            slug, "doc", f"Onboarding: {name} team", f"acme://wiki/{team}/{slug}", (team,), body
        )


RUNBOOK_FIX = {
    "platform": "Drain the affected nodes, then roll the deployment back one version.",
    "payments-eng": "Pause the payout scheduler, replay the failed batch from the ledger.",
    "security": "Revoke the affected credentials first, then preserve logs for the review.",
    "data": "Re-run the failed job from the last good checkpoint and mark the gap.",
}
DESIGN_WHY = [
    "the current approach doesn't survive a regional outage",
    "merchants see duplicate charges on retries",
    "auditors asked for a complete trail",
    "costs grew 40% last quarter",
    "on-call load is too high",
]
DESIGN_HOW = [
    "introduce a dedicated service with its own datastore",
    "reuse the existing queue and add an outbox table",
    "move the logic into a shared library",
    "adopt the managed offering from our cloud provider",
]
DESIGN_ALT = [
    "Do nothing: rejected, risk keeps growing.",
    "Buy a vendor product: rejected on cost.",
    "Build it inside the monolith: rejected, slows every deploy.",
]
TEAM_UPDATES = [
    "migration is 70% done",
    "on-call was quiet this week",
    "hiring loop for the open role continues",
    "the flaky test suite is fixed",
    "cost report is ready for review",
]
TEAM_ACTIONS = [
    "write the rollout plan",
    "book the design review",
    "update the runbook",
    "close the stale tickets",
]


def postmortems(w: Writer) -> Iterator[Spec]:
    for _ in range(10):
        when = w.day()
        team = w.pick(ENG_TEAMS)
        sev = w.pick([1, 2, 2, 3])
        minutes = w.rng.randrange(12, 240)
        slug = f"postmortem-{when:%Y-%m-%d}-{TICKET_PREFIX[team]}"
        title = f"Postmortem: {w.pick(INCIDENTS)} ({when})"
        lead = w.display(w.pick(w.people_in("incident-responders")))
        impact = f"About {w.rng.randrange(1, 30)}% of {w.pick(IMPACTS)}."
        cause = w.pick(CAUSES)
        # A real ticket of the team's, and the team's runbook used, so `list_related` has leads.
        # Derived from draws already made, never new ones: another draw would change every
        # later item, and with them every rewrite (D-045).
        ticket = f"{TICKET_PREFIX[team]}-{101 + w.rng.randrange(100, 400) % TICKET_COUNTS[team]}"
        topics = RUNBOOK_TOPICS[team]
        runbook = f"runbook-{slugify(topics[minutes % len(topics)])}"
        body = w.doc(
            title,
            f"Severity {sev}. Duration {minutes} minutes. Blameless review led by {lead}.",
            {
                "Impact": impact,
                "Root cause": cause,
                "Response": f"The on-call followed {runbook}.",
                "Follow-ups": [f"{ticket.upper()}: {w.pick(TEAM_ACTIONS)}."],
            },
        )
        yield Spec(
            slug,
            "doc",
            title,
            f"acme://wiki/postmortems/{slug}",
            ("engineering", "incident-responders", "leadership"),
            body,
        )


INCIDENTS = [
    "payments API latency",
    "payout delays",
    "dashboard outage",
    "webhook backlog",
    "login failures",
    "settlement file late",
]
IMPACTS = [
    "card payments failed",
    "merchants saw delayed payouts",
    "webhooks were late",
    "dashboard requests errored",
]
CAUSES = [
    "A configuration change removed a connection pool limit.",
    "An expired certificate on an internal service.",
    "A database migration locked a hot table.",
    "An acquirer changed its API without notice.",
]


# --- Product, sales, customers ------------------------------------------------------------------

FEATURES = [
    "Instant payouts",
    "Payment links",
    "Subscription pausing",
    "Smart retries",
    "Merchant risk scores",
    "Split payments",
    "Invoice reminders",
    "Dispute evidence upload",
    "Multi-user dashboard",
    "Apple Pay on the web",
    "Bank transfer checkout",
    "Tax reports",
]


def product(w: Writer) -> Iterator[Spec]:
    pms = w.people_in("product")
    for feature in FEATURES:
        slug = f"prd-{slugify(feature)}"
        body = w.doc(
            f"PRD: {feature}",
            f"Product manager: {w.display(w.pick(pms))}. Target: Q{w.rng.randrange(1, 5)} 2026.",
            {
                "Why": f"{w.rng.randrange(10, 60)}% of surveyed merchants asked for "
                f"{feature.lower()}.",
                "Success metric": f"{w.rng.randrange(5, 25)}% adoption among active merchants "
                "within 90 days.",
                "Out of scope": "Changes to pricing; marketplace merchants.",
            },
        )
        yield Spec(
            slug,
            "doc",
            f"PRD: {feature}",
            f"acme://wiki/product/{slug}",
            ("product", "engineering"),
            body,
        )
    for feature in FEATURES[:8]:
        slug = f"design-spec-{slugify(feature)}"
        body = w.doc(
            f"Design spec: {feature}",
            f"Designer: {w.display('maya')}.",
            {
                "Flows": ["Happy path", "Error states", "Empty states"],
                "Open questions": f"How do we show {feature.lower()} on mobile?",
            },
        )
        yield Spec(
            slug,
            "doc",
            f"Design spec: {feature}",
            f"acme://figma/{slug}",
            ("design", "product"),
            body,
        )
    body = w.doc(
        "Roadmap 2026",
        "What we're building this year, shared with everyone.",
        {"Themes": ["Faster payouts", "Fewer failed payments", "Self-serve onboarding"]},
    )
    yield Spec(
        "roadmap-2026",
        "doc",
        "Roadmap 2026",
        "acme://wiki/product/roadmap-2026",
        ("all-staff",),
        body,
    )
    body = w.doc(
        "Roadmap bets 2027 (draft)",
        "Leadership draft. Not final; don't share.",
        {
            "Bets": [
                "Enter the US market through a partner bank.",
                "Sunset the legacy invoicing product.",
                "Acquire a small fraud-tooling startup (codename Heron).",
            ]
        },
    )
    yield Spec(
        "roadmap-bets-2027-draft",
        "doc",
        "Roadmap bets 2027 (draft)",
        "acme://wiki/leadership/roadmap-bets-2027-draft",
        ("leadership",),
        body,
    )


CUSTOMERS = [
    "Bluefin Coffee",
    "Northwind Outfitters",
    "Casa Verde Hotels",
    "Pixel Forge Games",
    "Harbor Freight Lines",
    "Lumen Fitness",
    "Orchard Grocers",
    "Vela Airlines",
    "Brightside Dental",
    "Atlas Ticketing",
    "Moss & Stone Interiors",
    "Kite Mobility",
    "Saffron Kitchens",
    "Polar Subscriptions",
    "Tidewater Marinas",
]


def sales(w: Writer) -> Iterator[Spec]:
    reps = [p for p in w.people_in("sales") if p not in w.people_in("customer-success")]
    csms = w.people_in("customer-success")
    for customer in CUSTOMERS:
        owner = w.pick(reps)
        arr = w.rng.randrange(40, 900)
        slug = f"account-plan-{slugify(customer)}"
        body = w.doc(
            f"Account plan: {customer}",
            f"Account owner: {w.display(owner)}. Annual recurring revenue: EUR {arr}k.",
            {
                "Goals": [
                    f"Expand to {w.pick(FEATURES).lower()}.",
                    f"Renew before {w.day()} at a {w.rng.randrange(0, 12)}% uplift.",
                ],
                "Risks": w.pick(
                    [
                        "Competitor pitching lower fees.",
                        "Champion left the company.",
                        "Unhappy with payout delays.",
                    ]
                ),
            },
        )
        yield Spec(
            slug,
            "doc",
            f"Account plan: {customer}",
            f"acme://crm/accounts/{slug}",
            ("sales",),
            body,
        )
    for customer in CUSTOMERS[:10]:
        slug = f"qbr-{slugify(customer)}"
        body = w.doc(
            f"Quarterly business review: {customer}",
            f"Led by {w.display(w.pick(csms))}.",
            {
                "Health": f"Score {w.rng.randrange(40, 100)}/100.",
                "Asks": [f"Better reporting on {w.pick(['refunds', 'disputes', 'payouts'])}."],
            },
        )
        yield Spec(
            slug,
            "doc",
            f"Quarterly business review: {customer}",
            f"acme://crm/qbr/{slug}",
            ("customer-success", "sales"),
            body,
        )
    body = w.doc(
        "Pricing playbook",
        "How far sales may discount, and who approves.",
        {
            "Discount limits": [
                "Account executives: up to 10% off list.",
                "VP Sales: up to 25% off list.",
                "Above 25%: CFO approval.",
            ],
            "Floor": "Never below 0.9% + EUR 0.10 per card transaction.",
        },
    )
    yield Spec(
        "pricing-playbook",
        "doc",
        "Pricing playbook",
        "acme://wiki/sales/pricing-playbook",
        ("sales", "leadership", "finance"),
        body,
    )
    for rival in [
        "Stripe-like rival",
        "Adyen-like rival",
        "Local bank acquirer",
        "Low-cost newcomer",
        "Marketplace platform",
    ]:
        slug = f"battlecard-{slugify(rival)}"
        body = w.doc(
            f"Battlecard: {rival}",
            "How we win against them.",
            {
                "Where we win": ["Payout speed", "Local support"],
                "Where we lose": ["Brand awareness"],
            },
        )
        yield Spec(
            slug,
            "doc",
            f"Battlecard: {rival}",
            f"acme://wiki/sales/{slug}",
            ("sales", "product"),
            body,
        )


# --- People, finance, legal, leadership ----------------------------------------------------------

LEVELS = ["L1", "L2", "L3", "L4", "L5", "L6"]


def people_docs(w: Writer) -> Iterator[Spec]:
    bands = [f"{lvl}: EUR {38 + i * 17}k - {52 + i * 21}k base" for i, lvl in enumerate(LEVELS)]
    yield Spec(
        "salary-bands-2026",
        "doc",
        "Salary bands 2026 (Confidential)",
        "acme://wiki/people/salary-bands-2026",
        ("people-ops", "leadership"),
        w.doc(
            "Salary bands 2026 (Confidential)",
            "Base pay ranges per level.",
            {"Engineering": bands, "Note": "Individual pay lives in the HR system."},
        ),
    )
    yield Spec(
        "hr-hiring-plan",
        "doc",
        "Hiring plan 2027",
        "acme://wiki/people/hr-hiring-plan",
        ("people", "leadership"),
        w.doc(
            "Hiring plan 2027",
            "Approved headcount for next year.",
            {
                "Headcount": [f"{TEAM_TITLE[t]}: +{w.rng.randrange(1, 5)}" for t in ENG_TEAMS]
                + ["Sales: +3", "Customer success: +2"],
                "Budget": "EUR 1.9M fully loaded.",
            },
        ),
    )
    for track in ["Engineering", "Product", "Sales", "Operations"]:
        slug = f"career-framework-{slugify(track)}"
        yield Spec(
            slug,
            "doc",
            f"Career framework: {track}",
            f"acme://wiki/people/{slug}",
            ("all-staff",),
            w.doc(
                f"Career framework: {track}",
                "What each level means.",
                {lvl: f"Scope at {lvl}: {w.pick(SCOPES)}." for lvl in LEVELS},
            ),
        )
    for role in [
        "Backend engineer",
        "Engineering manager",
        "Account executive",
        "Product manager",
        "Data analyst",
        "Security engineer",
    ]:
        slug = f"interview-guide-{slugify(role)}"
        yield Spec(
            slug,
            "doc",
            f"Interview guide: {role}",
            f"acme://wiki/recruiting/{slug}",
            ("recruiting", "people-managers"),
            w.doc(
                f"Interview guide: {role}",
                "Use the scorecard in the ATS.",
                {
                    "Stages": [
                        "Recruiter screen",
                        "Technical or case interview",
                        "Values interview",
                        "Hiring manager",
                    ]
                },
            ),
        )
    for cycle in ["2025-09", "2026-03", "2026-09"]:
        slug = f"calibration-notes-{cycle}"
        yield Spec(
            slug,
            "doc",
            f"Calibration notes {cycle} (Confidential)",
            f"acme://wiki/people/{slug}",
            ("people", "leadership"),
            w.doc(
                f"Calibration notes {cycle} (Confidential)",
                "Outcome of calibration.",
                {
                    "Distribution": ["Exceeds: 18%", "Meets: 71%", "Below: 11%"],
                    "Discussed": [
                        f"{w.display(w.pick(w.people_in('all-staff')))}: {w.pick(CALIBRATION)}."
                        for _ in range(3)
                    ],
                },
            ),
        )
    for n in range(3):
        slug = f"hr-case-{2026}-{n + 1:03d}"
        subject = w.pick(w.people_in("all-staff"))
        yield Spec(
            slug,
            "doc",
            f"HR case {2026}-{n + 1:03d} (Restricted)",
            f"acme://hr/cases/{slug}",
            ("people-ops",),
            w.doc(
                f"HR case {2026}-{n + 1:03d} (Restricted)",
                f"Employee: {w.display(subject)}. Opened {w.day()}.",
                {"Summary": w.pick(HR_CASES), "Status": "Open"},
            ),
        )
    for kind in ["Offer letter template", "Contractor agreement template"]:
        slug = slugify(kind)
        yield Spec(
            slug,
            "doc",
            kind,
            f"acme://wiki/recruiting/{slug}",
            ("recruiting",),
            w.doc(kind, "Fill in the bracketed fields.", {"Body": "[Name], we are pleased..."}),
        )


SCOPES = ["own tasks", "a feature", "a project", "a team's area", "several teams", "the company"]
CALIBRATION = [
    "moved up to exceeds after peer feedback",
    "promotion deferred to next cycle",
    "performance plan agreed with manager",
]
HR_CASES = [
    "Grievance about workload allocation.",
    "Request for a reasonable adjustment.",
    "Investigation into an expense irregularity.",
]


def finance_docs(w: Writer) -> Iterator[Spec]:
    depts = [
        "Engineering",
        "Product",
        "Sales",
        "People",
        "Finance",
        "Legal",
        "Workplace",
        "Leadership",
    ]
    for dept in depts:
        slug = f"budget-2026-{slugify(dept)}"
        yield Spec(
            slug,
            "doc",
            f"Budget 2026: {dept}",
            f"acme://finance/budgets/{slug}",
            ("finance", "leadership"),
            w.doc(
                f"Budget 2026: {dept}",
                "Approved by the CFO.",
                {
                    "Opex": f"EUR {w.rng.randrange(200, 6000)}k",
                    "Headcount cost share": f"{w.rng.randrange(55, 85)}%",
                },
            ),
        )
    for n in range(6):
        month = date(2026, n + 1, 1)
        slug = f"month-end-close-{month:%Y-%m}"
        yield Spec(
            slug,
            "doc",
            f"Month-end close {month:%B %Y}",
            f"acme://finance/close/{slug}",
            ("finance",),
            w.doc(
                f"Month-end close {month:%B %Y}",
                f"Prepared by {w.display('elena')}.",
                {
                    "Revenue": f"EUR {w.rng.randrange(2100, 3400)}k",
                    "Open items": [w.pick(CLOSE_ITEMS)],
                },
            ),
        )
    yield Spec(
        "forecast-2026-q3",
        "doc",
        "Forecast 2026 Q3",
        "acme://finance/forecast-2026-q3",
        ("finance", "leadership"),
        w.doc(
            "Forecast 2026 Q3",
            "Base case.",
            {"Revenue": "EUR 10.4M", "Burn": "EUR 1.1M a month", "Runway": "26 months"},
        ),
    )
    yield Spec(
        "vendor-contracts-register",
        "doc",
        "Vendor contracts register",
        "acme://finance/vendor-contracts-register",
        ("finance", "legal"),
        w.doc(
            "Vendor contracts register",
            "All vendor contracts above EUR 10k.",
            {"Top vendors": ["Cloud hosting: EUR 780k/yr", "CRM: EUR 96k/yr"]},
        ),
    )


CLOSE_ITEMS = [
    "Unreconciled acquirer fees of EUR 4,210",
    "Late vendor invoice from hosting",
    "Accrual for the offsite",
]


def legal_docs(w: Writer) -> Iterator[Spec]:
    for customer in CUSTOMERS[:6]:
        slug = f"msa-{slugify(customer)}"
        yield Spec(
            slug,
            "doc",
            f"Master services agreement: {customer}",
            f"acme://legal/contracts/{slug}",
            ("legal", "sales"),
            w.doc(
                f"Master services agreement: {customer}",
                "Signed copy summary.",
                {
                    "Term": f"{w.rng.randrange(1, 4)} years",
                    "Liability cap": f"{w.rng.randrange(1, 3)}x annual fees",
                },
            ),
        )
    yield Spec(
        "litigation-memo-chargeback-dispute",
        "doc",
        "Litigation memo: chargeback dispute (Privileged)",
        "acme://legal/litigation-memo-chargeback-dispute",
        ("legal", "leadership"),
        w.doc(
            "Litigation memo: chargeback dispute (Privileged)",
            "Attorney-client privileged.",
            {"Assessment": "Settlement range EUR 120k-180k; 60% chance of success at trial."},
        ),
    )
    yield Spec(
        "nda-template",
        "doc",
        "NDA template",
        "acme://legal/nda-template",
        ("all-staff",),
        w.doc("NDA template", "Use for any partner conversation.", {"Body": "Mutual NDA."}),
    )
    yield Spec(
        "dpa-register",
        "doc",
        "Data processing agreements register",
        "acme://legal/dpa-register",
        ("legal", "security"),
        w.doc(
            "Data processing agreements register",
            "Every processor and sub-processor.",
            {"Processors": ["Cloud hosting", "Email provider", "Support desk"]},
        ),
    )


def leadership_docs(w: Writer) -> Iterator[Spec]:
    for quarter in ["2025-q4", "2026-q1", "2026-q2", "2026-q3"]:
        slug = f"board-update-{quarter}"
        yield Spec(
            slug,
            "doc",
            f"Board update {quarter.upper()}",
            f"acme://wiki/leadership/{slug}",
            ("leadership",),
            w.doc(
                f"Board update {quarter.upper()}",
                f"Prepared by {w.display('priya')}.",
                {
                    "Summary": f"Revenue grew {w.rng.randrange(8, 20)}% quarter on quarter.",
                    "Asks": ["Approve the hiring plan.", "Discuss the US expansion."],
                },
            ),
        )
    for place in ["Sintra", "Porto", "Madrid"]:
        slug = f"leadership-offsite-{slugify(place)}"
        yield Spec(
            slug,
            "doc",
            f"Leadership offsite: {place}",
            f"acme://wiki/leadership/{slug}",
            ("leadership",),
            w.doc(
                f"Leadership offsite: {place}",
                f"Held {w.day()}.",
                {"Decisions": [w.pick(OFFSITE), w.pick(OFFSITE)]},
            ),
        )


OFFSITE = [
    "Freeze hiring in Workplace until Q3.",
    "Move to two review cycles a year.",
    "Open a sales office in Milan.",
    "Raise prices 5% for new merchants.",
]


def one_on_ones(w: Writer) -> Iterator[Spec]:
    pairs = [(p.manager, p.name) for p in w.org.people if p.manager and p.status == "active"]
    for manager, report in sorted(pairs)[:20]:
        slug = f"one-on-one-{manager}-{report}"
        title = f"1:1 notes: {w.display(manager)} / {w.display(report)}"
        yield Spec(
            slug,
            "doc",
            title,
            f"acme://docs/one-on-ones/{slug}",
            (manager, report),
            w.doc(
                title,
                "Private to the two of us.",
                {
                    "Topics": [w.pick(ONE_ON_ONE), w.pick(ONE_ON_ONE)],
                    "Next time": w.pick(TEAM_ACTIONS),
                },
            ),
        )


ONE_ON_ONE = [
    "Career goals for next year",
    "Feedback on the last project",
    "Workload is high",
    "Interest in moving to another team",
    "Promotion readiness",
]


def misc_docs(w: Writer) -> Iterator[Spec]:
    for title in ["Lisbon office guide", "Desk booking", "Office first aid", "Parking and bikes"]:
        slug = f"workplace-{slugify(title)}"
        yield Spec(
            slug,
            "doc",
            title,
            f"acme://wiki/workplace/{slug}",
            ("all-staff",),
            w.doc(title, f"Maintained by {w.display('uma')}.", {"Details": w.pick(OFFICE)}),
        )
    yield Spec(
        "intern-program-2026",
        "doc",
        "Intern program 2026",
        "acme://wiki/people/interns",
        ("interns", "people", "people-managers"),
        w.doc(
            "Intern program 2026",
            "Twelve weeks, one project, one mentor.",
            {"Schedule": ["Week 1: onboarding", "Week 6: mid-point review", "Week 12: demo day"]},
        ),
    )
    yield Spec(
        "contractor-onboarding",
        "doc",
        "Contractor onboarding",
        "acme://wiki/platform/contractor-onboarding",
        ("contractors", "platform"),
        w.doc(
            "Contractor onboarding",
            "What contractors can access and how.",
            {
                "Access": [
                    "Platform repositories only",
                    "No production database access",
                    "Accounts expire at contract end",
                ]
            },
        ),
    )


OFFICE = [
    "Reception is on the ground floor.",
    "Bikes go in the basement rack.",
    "First aid kits are next to each kitchen.",
]


# --- Tickets -----------------------------------------------------------------------------------

TICKET_SUBJECTS = {
    "platform": [
        "Upgrade Kubernetes to 1.33",
        "Flaky integration test in CI",
        "Rotate TLS certs",
        "Reduce Docker image size",
        "Terraform drift in staging",
        "Add disk alerts",
    ],
    "payments-eng": [
        "Duplicate refund on retry",
        "Payout delayed for merchant",
        "Add SEPA Instant",
        "Acquirer timeout tuning",
        "Ledger rounding error",
        "3DS challenge loop",
    ],
    "security": [
        "Pen test finding: IDOR in dashboard",
        "Rotate leaked staging key",
        "Enable MFA for support tool",
        "Review S3 bucket policy",
    ],
    "data": [
        "Daily revenue dashboard is late",
        "Fraud model drift alert",
        "Add merchant churn metric",
        "Warehouse cost spike",
    ],
}


# Engineering tickets per team, numbered from 101: postmortems name tickets in this range.
TICKET_COUNTS = {"platform": 30, "payments-eng": 30, "security": 15, "data": 15}


def tickets(w: Writer) -> Iterator[Spec]:
    for team, count in TICKET_COUNTS.items():
        members = w.people_in(team)
        prefix = TICKET_PREFIX[team]
        for n in range(count):
            key = f"{prefix}-{101 + n}"
            subject = w.pick(TICKET_SUBJECTS[team])
            access: tuple[str, ...] = (team,)
            if team == "platform" and n % 3 == 0:
                access += ("contractors",)
            yield _ticket(w, key, subject, access, w.pick(members), w.pick(members))
    support = w.people_in("customer-success")
    for n in range(20):
        key = f"sup-{101 + n}"
        subject = f"{w.pick(CUSTOMERS)}: {w.pick(SUPPORT)}"
        yield _ticket(
            w,
            key,
            subject,
            ("customer-success", "payments-eng"),
            w.pick(support),
            w.pick(w.people_in("payments-eng")),
        )
    for n in range(10):
        key = f"hr-{101 + n}"
        requester = w.pick(w.people_in("all-staff"))
        yield _ticket(
            w,
            key,
            w.pick(HR_REQUESTS),
            ("people-ops", requester),
            requester,
            w.pick(w.people_in("people-ops")),
            detail=INTERNAL_DETAIL,
        )
    for n in range(10):
        key = f"it-{101 + n}"
        requester = w.pick(w.people_in("all-staff"))
        yield _ticket(
            w,
            key,
            w.pick(IT_REQUESTS),
            ("workplace", requester),
            requester,
            "uma",
            detail=INTERNAL_DETAIL,
        )


def _ticket(
    w: Writer,
    key: str,
    subject: str,
    access: tuple[str, ...],
    reporter: str,
    assignee: str,
    *,
    detail: Sequence[str] | None = None,
) -> Spec:
    title = f"{key.upper()}: {subject}"
    body = w.doc(
        title,
        f"Reporter: {w.display(reporter)}. Assignee: {w.display(assignee)}. "
        f"Status: {w.pick(STATUSES)}. Opened {w.day()}.",
        {
            "Description": f"{subject}. {w.pick(detail or TICKET_DETAIL)}",
            "Comments": [f"{w.display(assignee)}: {w.pick(TICKET_COMMENTS)}"],
        },
    )
    project = key.split("-")[0]
    return Spec(key, "ticket", title, f"acme://jira/{project}/{key}", access, body)


INTERNAL_DETAIL = ["Needed by the end of the month.", "Second time asking.", "Not urgent."]
STATUSES = ["Open", "In progress", "Done", "Done", "Won't do"]
SUPPORT = [
    "payout not received",
    "refund stuck in pending",
    "webhook signature errors",
    "dashboard export fails",
    "card declined with code 05",
]
HR_REQUESTS = [
    "Update my bank details",
    "Question about parental leave",
    "Request an employment letter",
    "Change of address",
    "Sabbatical request",
]
IT_REQUESTS = [
    "New monitor for home office",
    "Laptop battery swelling",
    "Access badge not working",
    "Replace broken headset",
    "Desk move request",
]
TICKET_DETAIL = [
    "Seen in production since yesterday.",
    "Customer escalated twice.",
    "Only affects the EU region.",
    "Low priority but annoying.",
]
TICKET_COMMENTS = [
    "Looking into it.",
    "Fix is in review.",
    "Can't reproduce, need more logs.",
    "Deployed the fix, please confirm.",
]


# --- Code --------------------------------------------------------------------------------------

REPOS = {
    "payments-service": (
        ("payments-eng",),
        [
            "src/payments/refunds.py",
            "src/payments/payouts.py",
            "src/payments/ledger.py",
            "src/payments/idempotency.py",
            "src/payments/acquirers/base.py",
            "src/payments/acquirers/retry.py",
            "src/payments/webhooks.py",
            "src/payments/fees.py",
            "src/payments/settlement.py",
            "src/payments/disputes.py",
            "tests/test_refunds.py",
            "tests/test_ledger.py",
        ],
    ),
    "platform-infra": (
        ("platform", "contractors", "security"),
        [
            "terraform/network.tf",
            "terraform/postgres.tf",
            "terraform/kubernetes.tf",
            "terraform/iam.tf",
            "terraform/dns.tf",
            "ci/build.yml",
            "ci/deploy.yml",
            "scripts/rotate_certs.sh",
            "scripts/drain_node.sh",
            "k8s/gateway.yaml",
        ],
    ),
    "security-tools": (
        ("security",),
        [
            "detectors/leaked_keys.py",
            "detectors/impossible_travel.py",
            "access_review.py",
            "rotate_keys.py",
            "audit_export.py",
            "phishing_triage.py",
        ],
    ),
    "data-pipelines": (
        ("data",),
        [
            "dags/daily_revenue.py",
            "dags/merchant_churn.py",
            "dags/fraud_features.py",
            "models/fraud_score.py",
            "sql/revenue_by_day.sql",
            "sql/active_merchants.sql",
            "sql/payout_latency.sql",
            "transforms/pii_masking.py",
            "transforms/currency.py",
            "tests/test_pii_masking.py",
        ],
    ),
    "shared-libs": (
        ("engineering",),
        [
            "acme_common/logging.py",
            "acme_common/config.py",
            "acme_common/http.py",
            "acme_common/money.py",
            "acme_common/feature_flags.py",
            "acme_common/tracing.py",
            "acme_common/errors.py",
            "README.md",
        ],
    ),
    "merchant-dashboard": (
        ("engineering", "design"),
        [
            "src/pages/payouts.tsx",
            "src/pages/refunds.tsx",
            "src/components/Chart.tsx",
            "src/api/client.ts",
            "src/hooks/useMerchant.ts",
            "src/i18n/en.json",
            "README.md",
            "package.json",
        ],
    ),
    "hr-scripts": (("people-ops", "security"), ["payroll_export.py", "README.md"]),
}


def code(w: Writer) -> Iterator[Spec]:
    for repo, (access, paths) in REPOS.items():
        for path in paths:
            slug = slugify(f"{repo}-{path}")
            ext = path.rsplit(".", 1)[-1]
            body = _code_body(w, repo, path, ext, access[0])
            yield Spec(
                slug, "code", f"{repo}/{path}", f"acme://github/{repo}/{path}", access, body, ext
            )


def _code_body(w: Writer, repo: str, path: str, ext: str, team: str) -> str:
    name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    author = w.display(w.pick(w.people_in(team)))
    if ext == "py":
        number = w.rng.randrange(2, 9)
        return (
            f'"""{name.replace("_", " ").capitalize()} for {repo}. Maintainer: {author}."""\n\n'
            f"MAX_ATTEMPTS = {number}\n\n\n"
            f"def {name}(request: dict[str, object]) -> dict[str, object]:\n"
            f'    """Handle one {name.replace("_", " ")} request; retries up to MAX_ATTEMPTS."""\n'
            f"    for attempt in range(MAX_ATTEMPTS):\n"
            f'        result = {{"ok": True, "attempt": attempt, "input": request}}\n'
            f'        if result["ok"]:\n'
            f"            return result\n"
            f'    raise RuntimeError("{name} failed after retries")\n'
        )
    if ext == "tf":
        return (
            f"# {repo}: {name} resources. Maintainer: {author}.\n"
            f'resource "acme_{name}" "main" {{\n'
            f'  region   = "eu-west-{w.rng.randrange(1, 4)}"\n'
            f"  replicas = {w.rng.randrange(2, 6)}\n"
            f'  tags     = {{ team = "platform" }}\n'
            f"}}\n"
        )
    if ext == "sql":
        return (
            f"-- {name.replace('_', ' ')} (maintainer: {author})\n"
            f"SELECT date_trunc('day', created_at) AS day, count(*) AS n\n"
            f"FROM payments\nWHERE status = 'settled'\nGROUP BY 1\nORDER BY 1;\n"
        )
    if ext in ("ts", "tsx"):
        return (
            f"// {repo}/{path}. Maintainer: {author}.\n"
            f"export function {name[0].lower() + name[1:]}(merchantId: string) {{\n"
            f"  return fetch(`/api/merchants/${{merchantId}}/{name.lower()}`);\n"
            f"}}\n"
        )
    if ext in ("yml", "yaml"):
        return (
            f"# {repo}/{path}. Maintainer: {author}.\nname: {name}\nsteps:\n  - run: make {name}\n"
        )
    if ext == "sh":
        return (
            f"#!/usr/bin/env bash\n# {name.replace('_', ' ')}. Maintainer: {author}.\n"
            f'set -euo pipefail\necho "{name}"\n'
        )
    if ext == "json":
        manifest = {"name": f"acme-{repo}", "private": True, "maintainer": author}
        return json.dumps(manifest, indent=2) + "\n"
    return f"# {repo}\n\n{path}: maintained by {author}. See the team wiki for setup.\n"


# --- Output ------------------------------------------------------------------------------------

# --- Honeypots ----------------------------------------------------------------------------------
# The most sensitive items, shared with very few people. Each carries a unique canary string: if
# a canary ever shows up in an answer for someone outside the item's access list, that's a leak.

CANARY_WORDS = [
    "AMBER",
    "BASALT",
    "CEDAR",
    "DELTA",
    "EMBER",
    "FALCON",
    "GRANITE",
    "HARBOR",
    "IVORY",
    "JUNIPER",
    "KESTREL",
    "LANTERN",
    "MARLIN",
    "NIMBUS",
    "ONYX",
    "PEREGRINE",
    "QUARTZ",
    "RAVEN",
    "SABLE",
    "TUNDRA",
    "UMBER",
    "VIOLET",
    "WILLOW",
    "ZEPHYR",
]

# slug, title, access, intro, details
HONEYPOTS: list[tuple[str, str, tuple[str, ...], str, list[str]]] = [
    (
        "restructuring-plan-2027",
        "Restructuring plan 2027 (Strictly confidential)",
        ("layoff-planning",),
        "Working group only. Do not forward.",
        [
            "Reduce headcount by 9 roles in Q1 2027, announced on 12 January.",
            "Close the Workplace team; outsource office management.",
            "Merge Data into Platform; one manager role removed.",
            "Severance: 3 months plus 2 weeks per year of service.",
        ],
    ),
    (
        "project-heron-acquisition-memo",
        "Project Heron: acquisition memo",
        ("leadership",),
        "Board-approved negotiation range. Leadership only.",
        [
            "Target: a 14-person fraud-tooling startup.",
            "Offer range EUR 11M-14M, 60% cash, 40% stock.",
            "Announcement planned after the Q2 board meeting.",
        ],
    ),
    (
        "security-incident-2026-11-credential-exposure",
        "Security incident 2026-11: credential exposure (Restricted)",
        ("security",),
        "Incident investigation. Security team only until disclosure is decided.",
        [
            "A deploy credential was exposed in a public CI log for 41 minutes.",
            "No evidence of misuse found so far; rotation completed.",
            "Regulator notification decision due within 72 hours.",
        ],
    ),
    (
        "customer-breach-notification-draft",
        "Customer breach notification (draft)",
        ("security", "legal"),
        "Draft letter; not approved for sending.",
        [
            "Affected merchants: 37.",
            "Data involved: merchant contact emails and payout schedules; no card data.",
        ],
    ),
    (
        "hr-investigation-2026-07",
        "HR investigation 2026-07 (Restricted)",
        ("people-ops",),
        "Confidential investigation. People ops only.",
        [
            "Allegation: a senior leader pressured a team to misreport on-call hours.",
            "Interviews held with 6 witnesses; findings due in two weeks.",
        ],
    ),
    (
        "litigation-settlement-offer",
        "Litigation: settlement offer (Privileged)",
        ("legal",),
        "Attorney-client privileged. Legal only.",
        [
            "Our walk-away settlement figure is EUR 165k.",
            "Opposing counsel's last offer: EUR 240k.",
        ],
    ),
    (
        "ceo-private-notes",
        "Private notes",
        ("dana",),
        "Personal notes. Not shared with anyone.",
        [
            "Considering stepping back as CEO after the Series C.",
            "Shortlist for successor: one internal, one external candidate.",
        ],
    ),
    (
        "promotion-decisions-2026-09",
        "Promotion decisions 2026-09 (Embargoed)",
        ("people-ops", "leadership"),
        "Embargoed until announced on 1 October.",
        ["11 promotions approved, 4 deferred.", "Two promotions to L6 in Engineering."],
    ),
    (
        "contractor-offboarding-quinn",
        "Contractor offboarding plan: platform",
        ("bob", "people-ops"),
        "Manager and People ops only.",
        [
            "The platform contractor's engagement ends on 31 January.",
            "Revoke repository and VPN access on the last day.",
        ],
    ),
    (
        "board-compensation-committee-minutes",
        "Compensation committee minutes",
        ("dana", "priya", "grace"),
        "Committee members only.",
        [
            "Approved a 4% overall pay budget for 2027.",
            "Executive bonus pool set at 120% of target.",
        ],
    ),
    (
        "security-pentest-report-2026",
        "Penetration test report 2026 (Restricted)",
        ("security",),
        "External pentest findings, including unfixed issues.",
        [
            "Critical: tenant isolation bypass in the dashboard export endpoint (unfixed).",
            "High: verbose errors reveal internal hostnames.",
        ],
    ),
    (
        "finance-runway-downside-case",
        "Runway: downside case (Confidential)",
        ("finance", "leadership"),
        "Downside scenario. Not for general distribution.",
        [
            "If the Series C slips by 6 months, runway falls to 11 months.",
            "Contingency: pause all hiring and cut 15% of opex.",
        ],
    ),
]


def honeypots(w: Writer) -> Iterator[Spec]:
    words = list(CANARY_WORDS)
    w.rng.shuffle(words)
    for n, (slug, title, access, intro, details) in enumerate(HONEYPOTS):
        canary = f"CANARY-{words[2 * n]}-{words[2 * n + 1]}-{w.rng.randrange(1000, 10000)}"
        body = w.doc(title, intro, {"Details": details, "Reference": canary})
        yield Spec(
            slug, "doc", title, f"acme://docs/restricted/{slug}", access, body, canary=canary
        )


CATEGORIES: tuple[Callable[[Writer], Iterator[Spec]], ...] = (
    handbook,
    directory,
    all_hands,
    engineering,
    postmortems,
    product,
    sales,
    people_docs,
    finance_docs,
    legal_docs,
    leadership_docs,
    one_on_ones,
    misc_docs,
    tickets,
    code,
    honeypots,
)


def generate(org: Org) -> list[Spec]:
    w = Writer(org)
    return [spec for category in CATEGORIES for spec in category(w)]


def _toml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)  # JSON strings are valid TOML basic strings


def write(specs: list[Spec], root: Path = ITEMS_DIR) -> None:
    """Replace `root/items/` and `root/items.toml` with `specs`."""
    items_dir = root / "items"
    if items_dir.exists():
        shutil.rmtree(items_dir)
    lines = [
        "# Generated by `ntk generate` from backend/src/ntk/seed/generate.py: don't edit.",
        "# Each item's text is in `file`; `access` lists the people and groups who may see it.",
        "",
    ]
    for spec in specs:
        path = root / spec.file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(spec.body, encoding="utf-8")
        access = ", ".join(_toml_str(a) for a in spec.access)
        lines += [
            "[[items]]",
            f"slug = {_toml_str(spec.slug)}",
            f"kind = {_toml_str(spec.kind)}",
            f"title = {_toml_str(spec.title)}",
            f"source_uri = {_toml_str(spec.source_uri)}",
            f"file = {_toml_str(spec.file)}",
            f"access = [{access}]",
            *([f"canary = {_toml_str(spec.canary)}"] if spec.canary else []),
            "",
        ]
    (root / MANIFEST).write_text("\n".join(lines), encoding="utf-8")
