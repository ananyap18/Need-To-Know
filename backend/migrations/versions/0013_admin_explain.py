"""`ntk_explain(subject, document_slug)`: why someone can or can't see a document, for admins.

Revision ID: 0013
Revises: 0012

An explanation names who a document is shared with, even when the subject can't see it, so
only members of the group `search-admins` may ask. The database decides who that is: the
function runs for the current identity and checks `ntk_current_principals()`, which already
honours the groups on the caller's fresh token (migration 0011). Anyone else, or no identity,
gets the error `NTK01` (NOT_ADMIN), whatever the arguments, so the refusal reveals nothing. Its
own code keeps it apart from real permission errors, which mean a misconfiguration.

The answer is JSON: `principals` (the subject's user and groups, each with its shortest
membership chain; NULL for an unknown user) and `access_list` (names the document is shared
with; NULL for an unknown slug). The rules are the ones `ntk.acl.resolver` uses on the admin
connection; tests check the two agree. The subject's groups are not narrowed: there is no
token for them, only the stored memberships that RLS uses when no token narrows them.

Each explanation is audited by the function itself (action `explain`), so no caller can skip
it. The app role may now insert only `answer` events, so it can't forge `explain` ones.

The function reads `document` and `document_access` and writes `audit_event`, all with forced
Row-Level Security, so its owner (the migration role) must bypass RLS: a superuser or a role
with BYPASSRLS. `tests/db/test_rls.py` checks this; a host where migrations run as an ordinary
role would make admins see only their own groups' documents.

Downgrading deletes every `explain` audit event (the old columns can't hold them).
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE audit_event DROP CONSTRAINT audit_event_action_check;
        ALTER TABLE audit_event
            ALTER COLUMN model DROP NOT NULL,
            ALTER COLUMN shown_chunk_ids DROP NOT NULL,
            ALTER COLUMN cited_chunk_ids DROP NOT NULL;
        ALTER TABLE audit_event ADD CONSTRAINT audit_event_action_check CHECK (
            (action = 'answer' AND model IS NOT NULL
                AND shown_chunk_ids IS NOT NULL AND cited_chunk_ids IS NOT NULL)
            OR (action = 'explain' AND model IS NULL
                AND shown_chunk_ids IS NULL AND cited_chunk_ids IS NULL)
        );
        ALTER POLICY audit_event_own_insert ON audit_event
            WITH CHECK (
                action = 'answer'
                AND user_id = ANY ((SELECT ntk_current_principals())::uuid[])
            );

        CREATE FUNCTION ntk_explain(subject text, document_slug text) RETURNS jsonb
            LANGUAGE plpgsql VOLATILE SECURITY DEFINER
            SET search_path = pg_catalog, public, pg_temp
        AS $fn$
        DECLARE
            caller uuid := NULLIF(current_setting('ntk.user_id', true), '')::uuid;
            subject_principals jsonb;
            shared_with jsonb;
        BEGIN
            IF caller IS NULL OR NOT EXISTS (
                SELECT 1 FROM principal g
                WHERE g.kind = 'group' AND g.name = 'search-admins'
                  AND g.id = ANY (ntk_current_principals())
            ) THEN
                RAISE EXCEPTION 'not allowed' USING ERRCODE = 'NTK01';
            END IF;

            WITH RECURSIVE reach (id, path, seen) AS (
                SELECT p.id, ARRAY[p.name], ARRAY[p.id]
                FROM principal p
                WHERE p.kind = 'user' AND p.name = subject
                UNION ALL
                SELECT g.id, r.path || g.name, r.seen || g.id
                FROM reach r
                JOIN group_member gm ON gm.member_id = r.id
                JOIN principal g ON g.id = gm.group_id
                WHERE NOT g.id = ANY (r.seen)
            ),
            shortest AS (
                SELECT DISTINCT ON (r.id) r.id, p.name, p.kind, r.path
                FROM reach r JOIN principal p ON p.id = r.id
                ORDER BY r.id, cardinality(r.path), r.path
            )
            SELECT jsonb_agg(
                jsonb_build_object('id', s.id, 'name', s.name, 'kind', s.kind, 'via', s.path)
                ORDER BY cardinality(s.path), s.name
            )
            INTO subject_principals
            FROM shortest s;

            SELECT to_jsonb(
                coalesce(array_agg(p.name ORDER BY p.name) FILTER (WHERE p.name IS NOT NULL), '{}')
            )
            INTO shared_with
            FROM document d
            LEFT JOIN document_access a ON a.document_id = d.id
            LEFT JOIN principal p ON p.id = a.principal_id
            WHERE d.slug = document_slug
            GROUP BY d.id;

            INSERT INTO audit_event (user_id, action, question, found)
            VALUES (
                caller,
                'explain',
                format('why can %s see %s', subject, document_slug),
                subject_principals IS NOT NULL AND shared_with IS NOT NULL
            );

            RETURN jsonb_build_object('principals', subject_principals, 'access_list', shared_with);
        END
        $fn$;
        REVOKE ALL ON FUNCTION ntk_explain(text, text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION ntk_explain(text, text) TO ntk_app;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP FUNCTION ntk_explain(text, text);
        DELETE FROM audit_event WHERE action = 'explain';
        ALTER POLICY audit_event_own_insert ON audit_event
            WITH CHECK (user_id = ANY ((SELECT ntk_current_principals())::uuid[]));
        ALTER TABLE audit_event DROP CONSTRAINT audit_event_action_check;
        ALTER TABLE audit_event
            ALTER COLUMN model SET NOT NULL,
            ALTER COLUMN shown_chunk_ids SET NOT NULL,
            ALTER COLUMN cited_chunk_ids SET NOT NULL;
        ALTER TABLE audit_event ADD CONSTRAINT audit_event_action_check
            CHECK (action IN ('answer'));
        """
    )
