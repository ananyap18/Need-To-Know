"""GitHub webhook deliveries: is it really from GitHub, and which org should be synced?

A delivery is trusted only if its `X-Hub-Signature-256` header is the HMAC-SHA256 of the exact
body under the shared secret (compared in constant time). Even then its content decides
nothing about access: a relevant event only names an org to sync again from GitHub (D-061), so
a forged, replayed or out-of-order delivery can at worst cause an extra sync.
"""

import hashlib
import hmac
import re
from typing import Any

MAX_BODY = 5 * 1024 * 1024  # bytes; GitHub's own cap is 25 MB, but access events are small

# Events that can change who reads what, or the text indexed (READMEs and issues).
EVENTS = frozenset(
    {
        "member",  # a collaborator added to or removed from a repository
        "membership",  # someone added to or removed from a team
        "organization",  # members added or removed, invitations accepted
        "public",  # a repository made public
        "push",  # a README may have changed
        "issues",
        "repository",  # created, deleted, renamed, transferred, visibility changed
        "team",  # created, deleted, edited (parent changes), repository access changed
        "team_add",  # a repository added to a team
    }
)
DELIVERY = re.compile(r"^[A-Za-z0-9-]{1,64}$")


def signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verified(secret: str, body: bytes, header: str | None) -> bool:
    if not secret or not header:
        return False
    return hmac.compare_digest(signature(secret, body), header)


def org_to_sync(event: str, payload: Any, orgs: frozenset[str]) -> str | None:
    """The org a verified delivery asks to sync, lowercase; None if it changes nothing we index."""
    if event not in EVENTS or not isinstance(payload, dict):
        return None
    org = payload.get("organization")
    login = org.get("login") if isinstance(org, dict) else None
    if not isinstance(login, str) or login.lower() not in orgs:
        return None
    return login.lower()


def configured_orgs(setting: str) -> frozenset[str]:
    return frozenset(o.strip().lower() for o in setting.split(",") if o.strip())
