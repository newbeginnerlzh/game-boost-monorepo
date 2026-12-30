"""Widen poster_contact and applicant_contact columns to VARCHAR(1024) for Fernet encryption at rest.

Revision ID: 20261229_0003
Revises: 20261229_0002
Create Date: 2026-12-29 23:48:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261229_0003"
down_revision: str | None = "20261229_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "tasks",
        "poster_contact",
        existing_type=sa.String(length=120),
        type_=sa.String(length=1024),
        existing_nullable=False,
    )
    op.alter_column(
        "task_applications",
        "applicant_contact",
        existing_type=sa.String(length=120),
        type_=sa.String(length=1024),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "task_applications",
        "applicant_contact",
        existing_type=sa.String(length=1024),
        type_=sa.String(length=120),
        existing_nullable=False,
    )
    op.alter_column(
        "tasks",
        "poster_contact",
        existing_type=sa.String(length=1024),
        type_=sa.String(length=120),
        existing_nullable=False,
    )
