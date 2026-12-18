"""Check the caller's Keycloak access token and return their username.

NeedToKnow and the mock HR service are separate products, so each verifies tokens itself
(`tests/test_boundaries.py` keeps them from importing each other); the rules are the same.
"""

from collections.abc import Callable
from typing import Any

import jwt

KeyResolver = Callable[[str], Any]  # token -> the public key that should have signed it
LEEWAY_SECONDS = 10


class InvalidToken(Exception):
    """The token is missing, malformed, expired, or not meant for this API."""


def jwks_resolver(jwks_url: str) -> KeyResolver:
    client = jwt.PyJWKClient(jwks_url, cache_keys=True)

    def resolve(token: str) -> Any:
        return client.get_signing_key_from_jwt(token).key

    return resolve


def username_from(token: str, *, resolve_key: KeyResolver, issuer: str, audience: str) -> str:
    """The `preferred_username` of a valid access token for `audience` from `issuer`."""
    try:
        claims = jwt.decode(
            token,
            resolve_key(token),
            algorithms=["RS256"],  # never accept "none" or HMAC with a public key
            issuer=issuer,
            audience=audience,
            leeway=LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except (jwt.PyJWTError, ValueError) as error:
        raise InvalidToken(type(error).__name__) from error
    if claims.get("typ") != "Bearer":
        raise InvalidToken("not an access token")
    username = claims.get("preferred_username")
    if not isinstance(username, str) or not username:
        raise InvalidToken("no username")
    return username
