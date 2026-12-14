"""Create projects table with DB-level stage CHECK constraint.

Revision ID: 0003_projects
Revises: 0002_clients_systems
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_projects"
down_revision: Union[str, Sequence[str], None] = "0002_clients_systems"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_system_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "stage",
            sa.String(length=20),
            server_default="requirements",
            nullable=False,
        ),
        sa.CheckConstraint(
            "stage IN ('requirements', 'planning', 'development', 'testing', 'released')",
            name="ck_projects_stage",
        ),
        sa.ForeignKeyConstraint(
            ["client_system_id"],
            ["client_systems.id"],
            name="fk_projects_client_system_id_client_systems",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_projects_client_system_id",
        "projects",
        ["client_system_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_projects_client_system_id", table_name="projects")
    op.drop_table("projects")
