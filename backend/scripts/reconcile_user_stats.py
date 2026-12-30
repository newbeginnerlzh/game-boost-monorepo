"""Reconcile denormalized user credit counters against tasks & reviews tables.

Usage:
  uv run python scripts/reconcile_user_stats.py --check   # Read-only audit (exit 1 on drift)
  uv run python scripts/reconcile_user_stats.py --fix     # Recompute & fix drifted counters
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.enums import ReviewRating, TaskStatus  # noqa: E402
from app.db.base import utc_now  # noqa: E402
from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models import Review, Task, User  # noqa: E402


@dataclass(slots=True)
class UserCounterDrift:
    user_id: int
    username: str
    field: str
    stored: int
    expected: int


async def compute_user_counter_drifts(
    db: AsyncSession, *, apply_fix: bool = False
) -> list[UserCounterDrift]:
    poster_counts = dict(
        (
            await db.execute(
                select(Task.poster_id, func.count(Task.id))
                .where(Task.status == TaskStatus.COMPLETED.value)
                .group_by(Task.poster_id)
            )
        ).all()
    )
    booster_counts = dict(
        (
            await db.execute(
                select(Task.accepted_booster_id, func.count(Task.id))
                .where(
                    Task.status == TaskStatus.COMPLETED.value,
                    Task.accepted_booster_id.is_not(None),
                )
                .group_by(Task.accepted_booster_id)
            )
        ).all()
    )
    good_counts = dict(
        (
            await db.execute(
                select(Review.reviewee_id, func.count(Review.id))
                .where(Review.rating == ReviewRating.GOOD.value)
                .group_by(Review.reviewee_id)
            )
        ).all()
    )
    bad_counts = dict(
        (
            await db.execute(
                select(Review.reviewee_id, func.count(Review.id))
                .where(Review.rating == ReviewRating.BAD.value)
                .group_by(Review.reviewee_id)
            )
        ).all()
    )

    users = (await db.scalars(select(User).order_by(User.id.asc()))).all()
    drifts: list[UserCounterDrift] = []

    for user in users:
        checks = [
            ("completed_as_poster", user.completed_as_poster, int(poster_counts.get(user.id, 0))),
            (
                "completed_as_booster",
                user.completed_as_booster,
                int(booster_counts.get(user.id, 0)),
            ),
            ("good_review_count", user.good_review_count, int(good_counts.get(user.id, 0))),
            ("bad_review_count", user.bad_review_count, int(bad_counts.get(user.id, 0))),
        ]
        user_dirty = False
        for field_name, stored, expected in checks:
            if stored != expected:
                drifts.append(
                    UserCounterDrift(
                        user_id=user.id,
                        username=user.username,
                        field=field_name,
                        stored=stored,
                        expected=expected,
                    )
                )
                if apply_fix:
                    setattr(user, field_name, expected)
                    user_dirty = True
        if user_dirty:
            user.updated_at = utc_now()

    if apply_fix and drifts:
        await db.commit()
    return drifts


async def _run(apply_fix: bool) -> int:
    async with AsyncSessionLocal() as session:
        drifts = await compute_user_counter_drifts(session, apply_fix=apply_fix)
    await engine.dispose()
    await asyncio.sleep(0.05)

    if not drifts:
        print("OK: zero counter drift across all users.")
        return 0

    mode = "FIXED" if apply_fix else "DRIFT DETECTED"
    print(f"{mode}: {len(drifts)} counter mismatch(es):")
    for d in drifts:
        print(
            f"  user#{d.user_id} ({d.username}) {d.field}: stored={d.stored}, expected={d.expected}"
        )
    return 0 if apply_fix else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit or repair user credit counters")
    parser.add_argument("--fix", action="store_true", help="Apply recomputed values to DB")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(apply_fix=args.fix)))


if __name__ == "__main__":
    main()
