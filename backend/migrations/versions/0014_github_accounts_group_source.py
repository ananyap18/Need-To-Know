"""GitHub accounts linked to users, and groups that know which system they come from.

Revision ID: 0014
Revises: 0013

`app_group.source` says who manages a group: `keycloak` (every group so far; the seed and
Keycloak's realm) or `github` (written by the GitHub sync, D-059). Token narrowing (migration
0011, D-039) checks a group against the fresh token's `groups` claim; Keycloak never puts
GitHub teams on a token, so narrowing now applies only to Keycloak groups and leaves GitHub
groups to the sync, which removes them when GitHub does.

Exempting GitHub groups must not let a dropped Keycloak group back in through them, so groups
nest only within a source: a group's member is a user or a group from the same source. With
that, a GitHub group is reached only from the user, through GitHub groups. A group's source
can't change while it has members or belongs to a group. `app_group.source_org` names the
GitHub organisation a group mirrors, so syncing one org never touches another's groups, even
when their names look alike.

`github_account` links a GitHub login (lowercase, as the mapping writes it) to at most one user
and a user to at most one login. Logins with no row belong to nobody here and the sync skips
them. Like the other identity tables, the app role gets no access to it.

Downgrading deletes every GitHub group, and with them the access they gave.
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

NARROWED_BY_SOURCE = """
CREATE OR REPLACE FUNCTION ntk_current_principals() RETURNS uuid[]
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
AS $fn$
    WITH RECURSIVE reach (id) AS (
        SELECT p.id
        FROM principal p
        WHERE p.kind = 'user'
          AND p.id = NULLIF(current_setting('ntk.user_id', true), '')::uuid
        UNION
        SELECT gm.group_id
        FROM group_member gm
        JOIN reach r ON gm.member_id = r.id
    ),
    narrowing AS (
        SELECT NULLIF(current_setting('ntk.groups', true), '')::jsonb AS names
    )
    SELECT coalesce(array_agg(r.id), '{}')
    FROM reach r
    JOIN principal p ON p.id = r.id
    LEFT JOIN app_group g ON g.principal_id = r.id
    CROSS JOIN narrowing n
    WHERE p.kind = 'user'
       OR n.names IS NULL
       OR g.source <> 'keycloak'
       OR p.name IN (SELECT jsonb_array_elements_text(n.names))
$fn$
"""

NARROWED = """
CREATE OR REPLACE FUNCTION ntk_current_principals() RETURNS uuid[]
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
AS $fn$
    WITH RECURSIVE reach (id) AS (
        SELECT p.id
        FROM principal p
        WHERE p.kind = 'user'
          AND p.id = NULLIF(current_setting('ntk.user_id', true), '')::uuid
        UNION
        SELECT gm.group_id
        FROM group_member gm
        JOIN reach r ON gm.member_id = r.id
    ),
    narrowing AS (
        SELECT NULLIF(current_setting('ntk.groups', true), '')::jsonb AS names
    )
    SELECT coalesce(array_agg(r.id), '{}')
    FROM reach r
    JOIN principal p ON p.id = r.id
    CROSS JOIN narrowing n
    WHERE p.kind = 'user'
       OR n.names IS NULL
       OR p.name IN (SELECT jsonb_array_elements_text(n.names))
$fn$
"""


def upgrade() -> None:
    op.execute(
        r"""
        ALTER TABLE app_group
            ADD COLUMN source text NOT NULL DEFAULT 'keycloak'
                CHECK (source IN ('keycloak', 'github')),
            -- The GitHub organisation a team's group mirrors; NULL for groups shared by every
            -- org (gh-public) and for Keycloak's groups.
            ADD COLUMN source_org text
                CHECK (source_org IS NULL OR (source = 'github' AND source_org <> ''));

        -- Groups nest only within a source (see the module docstring).
        CREATE FUNCTION ntk_group_member_same_source() RETURNS trigger
            LANGUAGE plpgsql
            SET search_path = pg_catalog, public
        AS $fn$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM app_group parent, app_group member
                WHERE parent.principal_id = NEW.group_id
                  AND member.principal_id = NEW.member_id
                  AND member.source <> parent.source
            ) THEN
                RAISE EXCEPTION 'groups nest only within a source'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $fn$;
        CREATE TRIGGER group_member_same_source
            BEFORE INSERT OR UPDATE ON group_member
            FOR EACH ROW EXECUTE FUNCTION ntk_group_member_same_source();

        CREATE FUNCTION ntk_group_source_fixed() RETURNS trigger
            LANGUAGE plpgsql
            SET search_path = pg_catalog, public
        AS $fn$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM group_member gm
                WHERE gm.group_id = NEW.principal_id
                   OR gm.member_id = NEW.principal_id
            ) THEN
                RAISE EXCEPTION 'a group in use keeps its source'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $fn$;
        CREATE TRIGGER group_source_fixed
            BEFORE UPDATE OF source ON app_group
            FOR EACH ROW WHEN (OLD.source IS DISTINCT FROM NEW.source)
            EXECUTE FUNCTION ntk_group_source_fixed();

        CREATE TABLE github_account (
            login   text PRIMARY KEY CHECK (login ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            user_id uuid NOT NULL UNIQUE REFERENCES app_user (principal_id) ON DELETE CASCADE
        );
        REVOKE ALL ON github_account FROM PUBLIC;
        """
    )
    op.execute(NARROWED_BY_SOURCE)


def downgrade() -> None:
    op.execute(NARROWED)
    op.execute(
        """
        DROP TABLE github_account;
        DROP TRIGGER group_source_fixed ON app_group;
        DROP FUNCTION ntk_group_source_fixed();
        DROP TRIGGER group_member_same_source ON group_member;
        DROP FUNCTION ntk_group_member_same_source();
        DELETE FROM principal p USING app_group g
            WHERE g.principal_id = p.id AND g.source <> 'keycloak';
        ALTER TABLE app_group DROP COLUMN source_org, DROP COLUMN source;
        """
    )
