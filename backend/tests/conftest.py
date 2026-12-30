import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings
from app.core.rate_limit import reset_rate_limiter
from app.db.session import get_db, ping_db
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    base = get_settings()
    return base.model_copy(
        update={
            "APP_ENV": "test",
            "DEBUG": False,
            "DATABASE_URL": base.TEST_DATABASE_URL,
        }
    )


async def _reset_test_schema(test_engine: AsyncEngine) -> None:
    """Drop all tables in the isolated test DB so non-transactional MySQL DDL recovers cleanly."""
    async with test_engine.begin() as conn:
        db_name = await conn.scalar(text("SELECT DATABASE()"))
        if not db_name or "test" not in str(db_name).lower():
            raise RuntimeError(f"Refusing to reset non-test database: {db_name!r}")

        rows = (await conn.execute(text("SHOW TABLES"))).fetchall()
        if rows:
            await conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            for (table_name,) in rows:
                await conn.execute(text(f"DROP TABLE IF EXISTS `{table_name}`"))
            await conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


@pytest.fixture(scope="session")
async def mysql_test_engine(test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    test_engine = create_async_engine(
        test_settings.TEST_DATABASE_URL,
        poolclass=NullPool,
    )
    ok, err = await ping_db(test_engine)
    if not ok:
        await test_engine.dispose()
        await asyncio.sleep(0.05)
        pytest.skip(
            f"MySQL test database unavailable ({err}). "
            "Configure TEST_DATABASE_URL and ensure MySQL 8.0 is running."
        )

    await _reset_test_schema(test_engine)

    # Run T0-1 migration lifecycle: upgrade head -> downgrade base -> upgrade head
    alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.attributes["sync_url"] = test_settings.sync_test_database_url
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    yield test_engine
    await test_engine.dispose()
    # Allow Windows ProactorEventLoop transport close callbacks to drain cleanly
    await asyncio.sleep(0.05)


@pytest.fixture
async def db_session(mysql_test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    reset_rate_limiter()
    session_factory = async_sessionmaker(
        bind=mysql_test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        # Clean all tables between tests while respecting MySQL FKs
        await session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table_name in (
            "audit_logs",
            "reports",
            "reviews",
            "task_applications",
            "tasks",
            "game_options",
            "users",
        ):
            await session.execute(text(f"TRUNCATE TABLE `{table_name}`"))
        await session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        await session.commit()
        yield session


@pytest.fixture
async def api_client(test_settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.fixture
async def mysql_api_client(
    test_settings: Settings,
    mysql_test_engine: AsyncEngine,
    db_session: AsyncSession,  # noqa: ARG001 - ensures clean truncated tables per test
) -> AsyncIterator[AsyncClient]:
    session_factory = async_sessionmaker(
        bind=mysql_test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    app.dependency_overrides.clear()
