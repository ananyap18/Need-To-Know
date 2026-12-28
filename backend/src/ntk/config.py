"""Settings from the environment, or from the repo's `.env` file when running locally."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import SplitResult, unquote, urlsplit

from psycopg.conninfo import make_conninfo
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from ntk.ingest.embedding import DEFAULT_MODEL
from ntk.search.rerank import DEFAULT_RERANKER

# backend/src/ntk/config.py -> repo root. Missing in containers, which is fine.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # The Postgres superuser: setup and migrations only, never for serving requests
    # (Row-Level Security does not apply to superusers).
    postgres_user: str = "ntk_admin"
    postgres_password: SecretStr = SecretStr("")
    postgres_db: str = "needtoknow"
    ntk_db_host: str = "localhost"
    ntk_db_port: int = 5432
    # Which database: "local" (the settings above) or "hosted", Neon's DATABASE_URL (D-066).
    # Only an explicit NTK_DB=hosted reaches the hosted one: DATABASE_URL alone changes nothing,
    # so local tools and tests never touch it by accident. Hosted connections require TLS.
    # DATABASE_URL_UNPOOLED (the direct endpoint) wins when set: Neon's pooler shares server
    # sessions between clients, so a session-level `SET ROLE` could outlive the command.
    ntk_db: Literal["local", "hosted"] = "local"
    database_url: SecretStr = SecretStr("")
    database_url_unpooled: SecretStr = SecretStr("")
    # The embedding model (a fastembed name), or "fake" for tests. See ntk.ingest.embedding.
    ntk_embedding_model: str = DEFAULT_MODEL
    # The reranker (a fastembed cross-encoder), "none" to skip it, or "fake" for tests.
    ntk_reranker: str = DEFAULT_RERANKER
    # The answer model: provider "ollama" (or "fake" in tests) and the provider's model name
    # ("cite-all" for the fake that cites every source, used by end-to-end tests).
    llm_provider: str = "ollama"
    llm_model: str = ""
    # Hosted models for the public demo (ntk.llm.models.PROVIDERS): LLM_PROVIDER=gemini (D-047)
    # or groq (D-043) with that provider's key.
    gemini_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    # The HR system's API (the mock HR service locally) for the agent's pay lookups (D-049).
    hr_base_url: str = "http://localhost:8100"
    # The GitHub connector (ntk.github.client): a read-only token for the org being synced.
    github_api_url: str = "https://api.github.com"
    github_token: SecretStr = SecretStr("")
    # Webhooks (ntk.github.webhook): the secret GitHub signs deliveries with, and the orgs
    # whose deliveries queue a sync (comma separated logins). An empty secret turns them off.
    github_webhook_secret: SecretStr = SecretStr("")
    github_orgs: str = "acme-labs"

    @field_validator("hr_base_url", "ntk_trace_endpoint", "github_api_url", "ntk_mcp_url")
    @classmethod
    def _over_https(cls, url: str) -> str:
        """Users' tokens go to HR with every pay lookup, the GitHub token with every sync, and
        traces describe what people asked for: all only over https, or to this machine."""
        parts = urlsplit(url)
        local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise ValueError("must use https (plain http only for localhost)")
        return url.rstrip("/")

    # Where Ollama listens: this machine only (never expose it; it has no authentication).
    ollama_base_url: str = "http://localhost:11434"
    # The API's own database login: a member of ntk_app only, so Row-Level Security always
    # applies (migration 0009). Its password is set with `ntk db api-password`.
    ntk_api_db_user: str = "ntk_api"
    ntk_api_db_password: SecretStr = SecretStr("")
    # The same login on the hosted database has its own password: NTK_DB=hosted uses this one.
    ntk_hosted_api_db_password: SecretStr = SecretStr("")
    # The hosted Keycloak's own database login (`ntk db keycloak`); it can't reach NeedToKnow's.
    hosted_keycloak_db_password: SecretStr = SecretStr("")
    # Signs the chat turns clients send back for follow-up questions (ntk.agent.history).
    ntk_history_key: SecretStr = SecretStr("")
    # Tracing (ntk.tracing): "off", "console", or "otlp" to send them to a viewer (Phoenix).
    ntk_trace: str = "off"
    ntk_trace_endpoint: str = "http://localhost:6006/v1/traces"
    # The Acme demo only: usernames any signed-in visitor may ask as ("view as"), comma
    # separated. Empty (the default) turns the feature off. Never set it for a real company.
    ntk_demo_view_as: str = ""
    # Sign-in: the API accepts Keycloak access tokens for this audience from this realm.
    keycloak_url: str = "http://localhost:8080"
    keycloak_realm: str = "acme"
    ntk_api_audience: str = "needtoknow-api"
    # The MCP server (ntk.mcp): its public URL (the OAuth resource; https unless local) and
    # the audience its tokens must carry, so a token issued for the API isn't accepted here.
    ntk_mcp_url: str = "http://localhost:8200/mcp"
    ntk_mcp_audience: str = "needtoknow-mcp"

    @property
    def demo_view_as(self) -> frozenset[str]:
        return frozenset(n.strip() for n in self.ntk_demo_view_as.split(",") if n.strip())

    @property
    def keycloak_issuer(self) -> str:
        return f"{self.keycloak_url.rstrip('/')}/realms/{self.keycloak_realm}"

    @property
    def keycloak_jwks_url(self) -> str:
        return f"{self.keycloak_issuer}/protocol/openid-connect/certs"

    def llm_spec(self) -> str:
        """The model spec for `ntk.llm.models.make_model`, e.g. "ollama:granite4:3b"."""
        if self.llm_provider == "fake":  # LLM_MODEL=cite-all picks the citing fake
            return f"fake:{self.llm_model}" if self.llm_model else "fake"
        if not self.llm_model:
            raise ValueError("LLM_MODEL is not set: add it to .env (see .env.example)")
        return f"{self.llm_provider}:{self.llm_model}"

    def hosted_api_keys(self) -> dict[str, str]:
        """Hosted providers' API keys by provider name, for `make_model`."""
        return {
            "gemini": self.gemini_api_key.get_secret_value(),
            "groq": self.groq_api_key.get_secret_value(),
        }

    def _hosted_url(self) -> SplitResult:
        direct = self.database_url_unpooled.get_secret_value()
        return urlsplit(direct or self.database_url.get_secret_value())

    def _server(self, dbname: str | None) -> dict[str, Any]:
        """Where the database is: host, port, dbname, plus TLS for the hosted one."""
        if self.ntk_db == "local":
            return {
                "host": self.ntk_db_host,
                "port": self.ntk_db_port,
                "dbname": dbname or self.postgres_db,
            }
        url = self._hosted_url()
        if url.scheme not in {"postgres", "postgresql"} or not url.hostname:
            raise ValueError("NTK_DB=hosted needs DATABASE_URL (postgresql://...), see D-066")
        return {
            "host": url.hostname,
            "port": url.port or 5432,
            "dbname": dbname or unquote(url.path.lstrip("/")),
            "sslmode": "require",
        }

    def _admin_login(self) -> tuple[str, str | None]:
        if self.ntk_db == "local":
            return self.postgres_user, self.postgres_password.get_secret_value() or None
        url = self._hosted_url()
        return unquote(url.username or ""), unquote(url.password) if url.password else None

    @property
    def api_db_password_name(self) -> str:
        """The setting that holds the API login's password for this database."""
        return "NTK_API_DB_PASSWORD" if self.ntk_db == "local" else "NTK_HOSTED_API_DB_PASSWORD"

    def api_db_password(self) -> str:
        """The API login's password for this database (local or hosted); never print it."""
        if self.ntk_db == "local":
            return self.ntk_api_db_password.get_secret_value()
        return self.ntk_hosted_api_db_password.get_secret_value()

    def api_conninfo(self, dbname: str | None = None) -> str | None:
        """Connection string for the API's login role, or None if its password isn't set.

        It contains the password: pass it straight to `connect`, never log or print it.
        """
        password = self.api_db_password()
        if not password:
            return None
        return make_conninfo(**self._server(dbname), user=self.ntk_api_db_user, password=password)

    def admin_conninfo(self, dbname: str | None = None) -> str:
        """Connection string for `psycopg.connect`, as the superuser.

        It contains the password: pass it straight to `connect`, never log or print it.
        """
        user, password = self._admin_login()
        return make_conninfo(**self._server(dbname), user=user, password=password)

    def admin_url(self, dbname: str | None = None) -> URL:
        """SQLAlchemy URL (for Alembic), as the superuser. Its str() hides the password."""
        user, password = self._admin_login()
        server = self._server(dbname)
        return URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=server["host"],
            port=server["port"],
            database=server["dbname"],
            query={"sslmode": server["sslmode"]} if "sslmode" in server else {},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
