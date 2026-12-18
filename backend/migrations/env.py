"""Alembic environment: runs the SQL migrations as the Postgres superuser."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from ntk.config import get_settings

# Tests pass the URL of their throwaway database; everything else uses the settings.
url: URL = context.config.attributes.get("url") or get_settings().admin_url()

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
