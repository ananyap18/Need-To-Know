"""Human-readable reports of permission decisions, for `ntk acl explain`.

Admin output: it names the access lists of documents the user can't see. Never show it to them.
"""

from ntk.acl.resolver import Decision, Principal

NOTICE = "Admin view: shows who hidden documents are shared with. Never show this to users."


def format_principals(user: str, principals: dict[str, Principal]) -> str:
    groups = [p for p in principals.values() if p.kind == "group"]
    lines = [f"{user} acts as {len(groups) + 1} principals:", f"  {user} (the user)"]
    lines += [f"  {p.name}: {p.chain}" for p in groups]
    if not groups:
        lines.append("  (in no groups)")
    return "\n".join(lines)


def format_decision(decision: Decision) -> str:
    verdict = "ALLOWED" if decision.allowed else "DENIED"
    shared = ", ".join(decision.access_list) or "nobody"
    lines = [f"{decision.user} → {decision.document}: {verdict}", f"  Shared with: {shared}"]
    if decision.allowed:
        lines.append("  Because:")
        lines += [f"    {m.chain} (on the access list)" for m in decision.matches]
    else:
        lines.append(f"  Because: {decision.reason}")
    return "\n".join(lines)
