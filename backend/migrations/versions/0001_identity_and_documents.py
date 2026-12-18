"""Identity (users, nested groups) and documents with access lists.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        r"""
        -- A principal is anyone or anything that can be granted access: a user or a group.
        CREATE TABLE principal (
            id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            kind text NOT NULL CHECK (kind IN ('user', 'group')),
            name text NOT NULL CHECK (name ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            UNIQUE (kind, name),
            UNIQUE (id, kind) -- lets app_user / app_group insist on the right kind
        );

        CREATE TABLE app_user (
            principal_id uuid PRIMARY KEY,
            kind         text NOT NULL DEFAULT 'user' CHECK (kind = 'user'),
            email        text NOT NULL UNIQUE,
            display_name text NOT NULL,
            FOREIGN KEY (principal_id, kind) REFERENCES principal (id, kind) ON DELETE CASCADE
        );

        CREATE TABLE app_group (
            principal_id uuid PRIMARY KEY,
            kind         text NOT NULL DEFAULT 'group' CHECK (kind = 'group'),
            display_name text NOT NULL,
            FOREIGN KEY (principal_id, kind) REFERENCES principal (id, kind) ON DELETE CASCADE
        );

        -- Members of a group are users or other groups (nested groups).
        CREATE TABLE group_member (
            group_id  uuid NOT NULL REFERENCES app_group (principal_id) ON DELETE CASCADE,
            member_id uuid NOT NULL REFERENCES principal (id) ON DELETE CASCADE,
            PRIMARY KEY (group_id, member_id),
            CHECK (group_id <> member_id)
        );
        -- Resolving a user's groups walks upward: member -> groups.
        CREATE INDEX group_member_member_idx ON group_member (member_id);

        CREATE TABLE document (
            id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            slug       text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            kind       text NOT NULL CHECK (kind IN ('doc', 'ticket', 'code')),
            title      text NOT NULL,
            body       text NOT NULL,
            source_uri text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );

        -- The access list: which principals may see a document.
        CREATE TABLE document_access (
            document_id  uuid NOT NULL REFERENCES document (id) ON DELETE CASCADE,
            principal_id uuid NOT NULL REFERENCES principal (id) ON DELETE CASCADE,
            PRIMARY KEY (document_id, principal_id)
        );
        CREATE INDEX document_access_principal_idx ON document_access (principal_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE document_access;
        DROP TABLE document;
        DROP TABLE group_member;
        DROP TABLE app_group;
        DROP TABLE app_user;
        DROP TABLE principal;
        """
    )
