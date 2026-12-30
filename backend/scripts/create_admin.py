"""Idempotent script to bootstrap the initial ADMIN user from environment variables."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.enums import UserRole  # noqa: E402
from app.db.session import AsyncSessionLocal, engine  # noqa: E402
from app.models.user import User  # noqa: E402

_hasher = PasswordHasher()


async def create_admin() -> str:
    settings = get_settings()
    if settings.is_production and (
        settings.SEED_ADMIN_PASSWORD == "ChangeMe123!" or len(settings.SEED_ADMIN_PASSWORD) < 12
    ):
        raise RuntimeError(
            "Refusing to bootstrap admin in production with default or weak (<12 chars) password."
        )
    async with AsyncSessionLocal() as session:
        existing = await session.scalar(
            select(User).where(User.username == settings.SEED_ADMIN_USERNAME)
        )
        if existing is not None:
            await engine.dispose()
            await asyncio.sleep(0.05)
            return f"Admin '{settings.SEED_ADMIN_USERNAME}' already exists (id={existing.id})."

        admin = User(
            username=settings.SEED_ADMIN_USERNAME,
            nickname=settings.SEED_ADMIN_NICKNAME,
            password_hash=_hasher.hash(settings.SEED_ADMIN_PASSWORD),
            role=UserRole.ADMIN.value,
            is_banned=False,
            token_version=1,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        await engine.dispose()
        await asyncio.sleep(0.05)
        return f"Created admin '{admin.username}' (id={admin.id})."


def main() -> None:
    print(asyncio.run(create_admin()))


if __name__ == "__main__":
    main()
