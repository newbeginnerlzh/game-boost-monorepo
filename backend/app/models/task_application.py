from datetime import datetime

from sqlalchemy import BigInteger, Computed, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.mysql import DATETIME, TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ApplicationStatus
from app.db.base import MYSQL_TABLE_ARGS, Base, utc_now


class TaskApplication(Base):
    __tablename__ = "task_applications"
    __table_args__ = (
        UniqueConstraint("task_id", "applicant_id", "active_guard", name="uq_app_active"),
        UniqueConstraint("task_id", "accepted_guard", name="uq_task_single_accepted"),
        Index("ix_app_applicant", "applicant_id", "created_at"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    applicant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    applicant_contact: Mapped[str] = mapped_column(String(1024), nullable=False)
    pitch_message: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ApplicationStatus.PENDING.value
    )
    close_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # MySQL 8.0 STORED generated columns + UNIQUE keys enforcing V1.1 invariants
    active_guard: Mapped[int | None] = mapped_column(
        TINYINT,
        Computed(
            "CASE WHEN status IN ('PENDING', 'ACCEPTED') THEN 1 ELSE NULL END",
            persisted=True,
        ),
        nullable=True,
    )
    accepted_guard: Mapped[int | None] = mapped_column(
        TINYINT,
        Computed(
            "CASE WHEN status = 'ACCEPTED' THEN 1 ELSE NULL END",
            persisted=True,
        ),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=utc_now, onupdate=utc_now
    )
