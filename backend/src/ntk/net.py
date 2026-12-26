"""HTTP helpers shared by the clients that send a credential (model API keys, user tokens)."""

import urllib.request
from typing import Any


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Refuse redirects: urllib would resend the Authorization header to wherever they point."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # urllib then raises the 3xx as an HTTPError


# Use `NO_REDIRECTS.open(request, timeout=...)` for any request carrying a secret.
NO_REDIRECTS = urllib.request.build_opener(_NoRedirects)
