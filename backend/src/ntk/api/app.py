"""FastAPI application. Run locally: uv run uvicorn ntk.api.app:app --reload"""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

import ntk


class Health(BaseModel):
    """Liveness only: says the process is up, touches no database or model, reveals no data."""

    status: Literal["ok"]
    version: str


def create_app() -> FastAPI:
    app = FastAPI(
        title="NeedToKnow",
        version=ntk.__version__,
        summary="Permission-aware AI search with a built-in leak tester.",
    )

    @app.get("/health", tags=["ops"])
    def health() -> Health:
        return Health(status="ok", version=ntk.__version__)

    return app


app = create_app()
