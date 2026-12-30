from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import TaskStatus, TaskVisibility
from app.db.base import MYSQL_TABLE_ARGS, Base, utc_now


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_hall", "visibility", "status", "game_option_id", "created_at"),
        Index("ix_tasks_hall_recent", "visibility", "status", "created_at"),
        Index("ix_tasks_poster", "poster_id", "created_at"),
        Index("ix_tasks_booster", "accepted_booster_id", "status"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    poster_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    game_option_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("game_options.id", ondelete="RESTRICT"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reward_note: Mapped[str] = mapped_column(String(120), nullable=False)
    poster_contact: Mapped[str] = mapped_column(String(1024), nullable=False)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default=TaskStatus.OPEN.value)
    visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default=TaskVisibility.VISIBLE.value
    )

    matched_application_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "task_applications.id",
            name="fk_tasks_matched_application_id",
            use_alter=True,
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    accepted_booster_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reopen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    completed_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DATETIME(fsp=6), nullable=False, default=utc_now, onupdate=utc_now
    )
