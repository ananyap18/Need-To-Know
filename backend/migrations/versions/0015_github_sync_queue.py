"""A queue of GitHub sync requests from webhooks, and a log of the syncs that ran.

Revision ID: 0015
Revises: 0014

A webhook only says that something changed in an org (D-061). The API checks its signature
and adds a row to `github_sync_request`; a trigger wakes the worker (`NOTIFY ntk_github_sync`),
which reads the org from GitHub again and syncs it. Nothing in a webhook decides who sees what.

The app role may only insert requests: it can't read, change or delete them, so a compromised
API can at worst ask for extra syncs. The worker runs as the admin. `github_sync_run` records
each sync: when the oldest request it answered arrived and when the new access was committed,
which is the freshness metric. Only admins read it.
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        r"""
        CREATE TABLE github_sync_request (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org         text NOT NULL CHECK (org ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
                                             AND length(org) <= 39),
            event       text NOT NULL CHECK (event ~ '^[a-z_]{1,64}$'),
            delivery    text CHECK (delivery ~ '^[A-Za-z0-9-]{1,64}$'),
            received_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX github_sync_request_org_idx ON github_sync_request (org, received_at);
        ALTER TABLE github_sync_request ENABLE ROW LEVEL SECURITY;
        ALTER TABLE github_sync_request FORCE ROW LEVEL SECURITY;
        CREATE POLICY github_sync_request_insert ON github_sync_request FOR INSERT
            TO ntk_app WITH CHECK (true);
        GRANT INSERT ON github_sync_request TO ntk_app;

        CREATE FUNCTION ntk_github_sync_notify() RETURNS trigger
            LANGUAGE plpgsql
            SET search_path = pg_catalog, public
        AS $fn$
        BEGIN
            PERFORM pg_notify('ntk_github_sync', NEW.org);
            RETURN NULL;
        END
        $fn$;
        CREATE TRIGGER github_sync_request_notify
            AFTER INSERT ON github_sync_request
            FOR EACH ROW EXECUTE FUNCTION ntk_github_sync_notify();

        CREATE TABLE github_sync_run (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org         text NOT NULL,
            reason      text NOT NULL CHECK (reason IN ('webhook', 'reconcile')),
            requested_at timestamptz,  -- the oldest webhook request answered (NULL: reconcile)
            started_at  timestamptz NOT NULL,
            finished_at timestamptz NOT NULL,
            changes     jsonb NOT NULL DEFAULT '{}',
            error       text
        );
        CREATE INDEX github_sync_run_org_idx ON github_sync_run (org, finished_at);
        ALTER TABLE github_sync_run ENABLE ROW LEVEL SECURITY;
        ALTER TABLE github_sync_run FORCE ROW LEVEL SECURITY;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE github_sync_run;
        DROP TABLE github_sync_request;
        DROP FUNCTION ntk_github_sync_notify();
        """
    )
