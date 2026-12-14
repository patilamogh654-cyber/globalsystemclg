"""Create clients and client_systems tables.

Revision ID: 0002_clients_systems
Revises: 0001_roles_employees
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_clients_systems"
down_revision: Union[str, Sequence[str], None] = "0001_roles_employees"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("contact_name", sa.String(length=120), nullable=False),
        sa.Column("contact_email", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=50), server_default="active", nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "client_systems",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=50), server_default="active", nullable=False),
        sa.ForeignKeyConstraint(
            ["client_id"],
            ["clients.id"],
            name="fk_client_systems_client_id_clients",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_client_systems_client_id",
        "client_systems",
        ["client_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_client_systems_client_id", table_name="client_systems")
    op.drop_table("client_systems")
    op.drop_table("clients")
