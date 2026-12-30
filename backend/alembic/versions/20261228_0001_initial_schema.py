"""Initial V1.1 MySQL 8.0 schema (7 tables + generated column guards).

Revision ID: 20261228_0001
Revises:
Create Date: 2026-12-28 21:15:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "20261228_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MYSQL_OPTS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_0900_ai_ci",
}


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("nickname", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="USER"),
        sa.Column("is_banned", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("completed_as_poster", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_as_booster", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("good_review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bad_review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancel_after_match_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        **MYSQL_OPTS,
    )

    op.create_table(
        "game_options",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("game_name", sa.String(length=64), nullable=False),
        sa.Column("server_name", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_game_options"),
        sa.UniqueConstraint("game_name", "server_name", name="uq_game_options_game_server"),
        **MYSQL_OPTS,
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("poster_id", sa.BigInteger(), nullable=False),
        sa.Column("game_option_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reward_note", sa.String(length=120), nullable=False),
        sa.Column("poster_contact", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("visibility", sa.String(length=24), nullable=False, server_default="VISIBLE"),
        sa.Column("matched_application_id", sa.BigInteger(), nullable=True),
        sa.Column("accepted_booster_id", sa.BigInteger(), nullable=True),
        sa.Column("reopen_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("cancelled_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["poster_id"], ["users.id"], name="fk_tasks_poster_id_users", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["game_option_id"],
            ["game_options.id"],
            name="fk_tasks_game_option_id_game_options",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["accepted_booster_id"],
            ["users.id"],
            name="fk_tasks_accepted_booster_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tasks"),
        **MYSQL_OPTS,
    )
    op.create_index(
        "ix_tasks_hall", "tasks", ["visibility", "status", "game_option_id", "created_at"]
    )
    op.create_index("ix_tasks_poster", "tasks", ["poster_id", "created_at"])
    op.create_index("ix_tasks_booster", "tasks", ["accepted_booster_id", "status"])

    op.create_table(
        "task_applications",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("applicant_id", sa.BigInteger(), nullable=False),
        sa.Column("applicant_contact", sa.String(length=120), nullable=False),
        sa.Column("pitch_message", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("close_reason", sa.String(length=32), nullable=True),
        sa.Column(
            "active_guard",
            mysql.TINYINT(),
            sa.Computed(
                "CASE WHEN status IN ('PENDING', 'ACCEPTED') THEN 1 ELSE NULL END",
                persisted=True,
            ),
            nullable=True,
        ),
        sa.Column(
            "accepted_guard",
            mysql.TINYINT(),
            sa.Computed(
                "CASE WHEN status = 'ACCEPTED' THEN 1 ELSE NULL END",
                persisted=True,
            ),
            nullable=True,
        ),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name="fk_task_applications_task_id_tasks", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["applicant_id"],
            ["users.id"],
            name="fk_task_applications_applicant_id_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_task_applications"),
        sa.UniqueConstraint("task_id", "applicant_id", "active_guard", name="uq_app_active"),
        sa.UniqueConstraint("task_id", "accepted_guard", name="uq_task_single_accepted"),
        **MYSQL_OPTS,
    )
    op.create_index("ix_app_applicant", "task_applications", ["applicant_id", "created_at"])

    # Deferred FK to break circular dependency cleanly between tasks and task_applications
    op.create_foreign_key(
        "fk_tasks_matched_application_id",
        "tasks",
        "task_applications",
        ["matched_application_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "reviews",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("reviewer_id", sa.BigInteger(), nullable=False),
        sa.Column("reviewee_id", sa.BigInteger(), nullable=False),
        sa.Column("rating", sa.String(length=16), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name="fk_reviews_task_id_tasks", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["users.id"], name="fk_reviews_reviewer_id_users", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["reviewee_id"], ["users.id"], name="fk_reviews_reviewee_id_users", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reviews"),
        sa.UniqueConstraint("task_id", "reviewer_id", name="uq_reviews_task_reviewer"),
        **MYSQL_OPTS,
    )
    op.create_index("ix_reviews_reviewee", "reviews", ["reviewee_id", "created_at"])

    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("target_task_id", sa.BigInteger(), nullable=False),
        sa.Column("reporter_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "reporter_account_age_ok",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("handle_status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("handled_by", sa.BigInteger(), nullable=True),
        sa.Column("handled_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["target_task_id"],
            ["tasks.id"],
            name="fk_reports_target_task_id_tasks",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"], ["users.id"], name="fk_reports_reporter_id_users", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["handled_by"], ["users.id"], name="fk_reports_handled_by_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
        sa.UniqueConstraint("target_task_id", "reporter_id", name="uq_reports_task_reporter"),
        **MYSQL_OPTS,
    )
    op.create_index("ix_reports_status", "reports", ["handle_status", "created_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name="fk_audit_logs_actor_id_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        **MYSQL_OPTS,
    )
    op.create_index("ix_audit_target", "audit_logs", ["target_type", "target_id", "created_at"])


def downgrade() -> None:
    # Note: In MySQL 8.0 InnoDB, DROP INDEX fails with Error 1553 when an index
    # backs a foreign key; DROP TABLE atomically removes the table, FKs, and indexes.
    op.drop_table("audit_logs")
    op.drop_table("reports")
    op.drop_table("reviews")

    # Break circular FK between tasks and task_applications before dropping either table
    op.drop_constraint("fk_tasks_matched_application_id", "tasks", type_="foreignkey")

    op.drop_table("task_applications")
    op.drop_table("tasks")
    op.drop_table("game_options")
    op.drop_table("users")
