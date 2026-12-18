"""The mock HR API: `GET /pay` (what you may see) and `GET /pay/{employee}`.

Run locally: `cd backend && uv run uvicorn mockhr.app:app --port 8100`.
"""

from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic_settings import BaseSettings, SettingsConfigDict

from mockhr.auth import InvalidToken, KeyResolver, jwks_resolver, username_from
from mockhr.directory import Employee, load_directory
from mockhr.pay import pay_for
from mockhr.rules import may_see_pay

REPO_ROOT = Path(__file__).resolve().parents[3]
REALM = "http://localhost:8080/realms/acme"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MOCKHR_")

    issuer: str = REALM
    audience: str = "mock-hr"
    jwks_url: str = f"{REALM}/protocol/openid-connect/certs"
    org_file: Path = REPO_ROOT / "data" / "acme" / "org.toml"


# The same answer for "not allowed" and "doesn't exist", so the API never confirms that a
# record exists.
NOT_FOUND = HTTPException(status_code=404, detail="Not found")
UNAUTHORIZED = HTTPException(
    status_code=401, detail="Invalid or missing token", headers={"WWW-Authenticate": "Bearer"}
)
bearer = HTTPBearer(auto_error=False)


def create_app(settings: Settings | None = None, resolve_key: KeyResolver | None = None) -> FastAPI:
    settings = settings or Settings()
    directory = load_directory(settings.org_file)

    @lru_cache(maxsize=1)
    def default_resolver() -> KeyResolver:
        return jwks_resolver(settings.jwks_url)

    def caller(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Employee | None:
        """The signed-in employee; None if the token is valid but names nobody we employ."""
        if credentials is None:
            raise UNAUTHORIZED
        try:
            name = username_from(
                credentials.credentials,
                resolve_key=resolve_key or default_resolver(),
                issuer=settings.issuer,
                audience=settings.audience,
            )
        except InvalidToken:
            raise UNAUTHORIZED from None
        return directory.get(name)

    Caller = Annotated[Employee | None, Depends(caller)]
    app = FastAPI(title="Mock HR (Acme)", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/pay")
    def list_pay(viewer: Caller) -> list[dict[str, Any]]:
        if viewer is None:
            return []
        return [
            asdict(record)
            for subject in directory.values()
            if may_see_pay(viewer, subject) and (record := pay_for(subject)) is not None
        ]

    @app.get("/pay/{employee}")
    def get_pay(employee: str, viewer: Caller) -> dict[str, Any]:
        subject = directory.get(employee)
        if viewer is None or subject is None or not may_see_pay(viewer, subject):
            raise NOT_FOUND
        record = pay_for(subject)
        if record is None:
            raise NOT_FOUND
        return asdict(record)

    return app


app = create_app()
