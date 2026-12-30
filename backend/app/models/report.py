from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ReportHandleStatus
from app.db.base import MYSQL_TABLE_ARGS, Base, utc_now


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("target_task_id", "reporter_id", name="uq_reports_task_reporter"),
        Index("ix_reports_status", "handle_status", "created_at"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    target_task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    reporter_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    reporter_account_age_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handle_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ReportHandleStatus.PENDING.value
    )
    handled_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    handled_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False, default=utc_now)
