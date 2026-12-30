"""Add ix_tasks_hall_recent index to eliminate filesort on default hall queries.

Revision ID: 20261229_0002
Revises: 20261228_0001
Create Date: 2026-12-29 10:36:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261229_0002"
down_revision: str | None = "20261228_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_tasks_hall_recent",
        "tasks",
        ["visibility", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_tasks_hall_recent", table_name="tasks")
