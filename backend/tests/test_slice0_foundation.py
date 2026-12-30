"""Slice 0 acceptance tests (T0-1, T0-2, T0-3): contracts, observability, and MySQL 8.0 guards."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    ErrorCode,
    ReviewRating,
    TaskStatus,
)
from app.core.state_machine import can_transition_application, can_transition_task
from app.main import create_app
from app.models import GameOption, Report, Review, Task, TaskApplication, User
from app.schemas.contract import TaskPublicOut

# ---------------------------------------------------------------------------
# Pure Contract, State Machine & Observability Tests (Always Run)
# ---------------------------------------------------------------------------


async def test_healthz_and_request_id_echo(api_client: AsyncClient) -> None:
    resp = await api_client.get("/healthz", headers={"X-Request-ID": "trace-slice0-001"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "trace-slice0-001"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"


async def test_contracts_endpoint_and_public_dto_isolation(api_client: AsyncClient) -> None:
    resp = await api_client.get("/api/v1/meta/contracts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["api_version"] == "v1.1"
    assert set(body["task_statuses"]) == {"OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"}
    assert set(body["task_visibilities"]) == {"VISIBLE", "AUTO_HIDDEN", "REMOVED"}
    assert body["max_task_reopen_count"] == 2
    assert body["auto_hide_report_threshold"] == 3

    # Poka-Yoke check: public DTO must NEVER declare any contact field
    public_fields = set(TaskPublicOut.model_fields.keys())
    assert "poster_contact" not in public_fields
    assert "booster_contact" not in public_fields
    assert "applicant_contact" not in public_fields


def test_settings_cors_origins_env_parsing_supports_plain_csv_and_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    assert Settings().CORS_ORIGINS == ["http://localhost:5173"]

    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com, https://b.example.com ,")
    assert Settings().CORS_ORIGINS == ["https://a.example.com", "https://b.example.com"]

    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example.com", "https://b.example.com"]')
    assert Settings().CORS_ORIGINS == ["https://a.example.com", "https://b.example.com"]

    monkeypatch.setenv("CORS_ORIGINS", "   ")
    assert Settings().CORS_ORIGINS == []


def test_frozen_state_machine_transitions() -> None:
    assert can_transition_task(TaskStatus.OPEN, TaskStatus.IN_PROGRESS)
    assert can_transition_task(TaskStatus.OPEN, TaskStatus.CANCELLED)
    assert not can_transition_task(TaskStatus.OPEN, TaskStatus.COMPLETED)
    assert can_transition_task(TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED)
    assert can_transition_task(TaskStatus.IN_PROGRESS, TaskStatus.OPEN)
    assert not can_transition_task(TaskStatus.COMPLETED, TaskStatus.OPEN)
    assert not can_transition_task(TaskStatus.CANCELLED, TaskStatus.OPEN)

    assert can_transition_application(ApplicationStatus.PENDING, ApplicationStatus.ACCEPTED)
    assert can_transition_application(ApplicationStatus.PENDING, ApplicationStatus.WITHDRAWN)
    assert can_transition_application(ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED)
    assert not can_transition_application(ApplicationStatus.WITHDRAWN, ApplicationStatus.PENDING)
    assert not can_transition_application(ApplicationStatus.REJECTED, ApplicationStatus.ACCEPTED)


async def test_production_error_handler_hides_traceback_and_docs() -> None:
    prod_app = create_app(
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY="prod-test-strong-random-secret-key-at-least-32-bytes",
            CONTACT_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
            CORS_ORIGINS=["https://app.example.com"],
        )
    )

    @prod_app.get("/_boom")
    async def _boom() -> None:
        raise RuntimeError("sensitive internal SQL string leaked")

    transport = ASGITransport(app=prod_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Docs disabled in production
        assert (await client.get("/docs")).status_code == 404
        assert (await client.get("/openapi.json")).status_code == 404

        # Unhandled error hides details & includes request_id
        resp = await client.get("/_boom")
        assert resp.status_code == 500
        body = resp.json()
        assert body["code"] == ErrorCode.INTERNAL_SERVER_ERROR.value
        assert body["details"] is None
        assert "sensitive internal SQL" not in resp.text
        assert body["request_id"] == resp.headers["X-Request-ID"]

        # CORS allows configured origin only
        preflight_ok = await client.options(
            "/healthz",
            headers={
                "Origin": "https://app.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight_ok.headers.get("access-control-allow-origin") == "https://app.example.com"

        preflight_blocked = await client.options(
            "/healthz",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in preflight_blocked.headers


async def test_readyz_degraded_returns_503(api_client: AsyncClient) -> None:
    with patch(
        "app.routers.health.ping_db", new=AsyncMock(return_value=(False, "OperationalError"))
    ):
        resp = await api_client.get("/readyz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["database"] == "error"
    assert body["database_dialect"] == "mysql"


# ---------------------------------------------------------------------------
# Live MySQL 8.0 Migration, Charset & Generated-Column Guard Tests (T0-1/2/3)
# ---------------------------------------------------------------------------


async def test_t0_1_all_seven_tables_exist_after_migration(
    mysql_test_engine: AsyncEngine,
) -> None:
    async with mysql_test_engine.connect() as conn:
        table_names = await conn.run_sync(
            lambda sync_conn: set(inspect(sync_conn).get_table_names())
        )

    expected = {
        "alembic_version",
        "users",
        "game_options",
        "tasks",
        "task_applications",
        "reviews",
        "reports",
        "audit_logs",
    }
    assert expected.issubset(table_names)


async def test_t0_2_utf8mb4_emoji_and_mysql_generated_column_guards(
    db_session: AsyncSession,
) -> None:
    poster = User(username="poster1", nickname="发单大佬🎮", password_hash="hash1")
    booster1 = User(username="booster1", nickname="国服打手🔥", password_hash="hash2")
    booster2 = User(username="booster2", nickname="通天代⚡", password_hash="hash3")
    game = GameOption(game_name="王者荣耀", server_name="微信区")
    db_session.add_all([poster, booster1, booster2, game])
    await db_session.flush()

    task = Task(
        poster_id=poster.id,
        game_option_id=game.id,
        title="🎮赛季末冲王者20星🔥",
        description="需要纯手打，拒接科技。",
        reward_note="50元/星",
        poster_contact="wx:poster_secret_123",
    )
    db_session.add(task)
    await db_session.commit()

    # Capture primitive IDs before any rollback() expires ORM attributes in async session
    poster_id = poster.id
    booster1_id = booster1.id
    booster2_id = booster2.id
    task_id = task.id

    # 1. Active guard blocks duplicate PENDING application by same user on same task
    app1 = TaskApplication(
        task_id=task_id,
        applicant_id=booster1_id,
        applicant_contact="wx:b1",
        pitch_message="国服在榜可接",
        status=ApplicationStatus.PENDING.value,
    )
    db_session.add(app1)
    await db_session.commit()
    app1_id = app1.id

    dup_app = TaskApplication(
        task_id=task_id,
        applicant_id=booster1_id,
        applicant_contact="wx:b1",
        pitch_message="重复提交",
        status=ApplicationStatus.PENDING.value,
    )
    db_session.add(dup_app)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # 2. After WITHDRAWN, active_guard becomes NULL -> user can reapply while keeping history
    app1_db = await db_session.get(TaskApplication, app1_id)
    assert app1_db is not None
    app1_db.status = ApplicationStatus.WITHDRAWN.value
    await db_session.commit()

    app1_reapply = TaskApplication(
        task_id=task_id,
        applicant_id=booster1_id,
        applicant_contact="wx:b1_new",
        pitch_message="重新申请",
        status=ApplicationStatus.PENDING.value,
    )
    db_session.add(app1_reapply)
    await db_session.commit()
    app1_reapply_id = app1_reapply.id

    rows = (
        await db_session.scalars(
            select(TaskApplication).where(
                TaskApplication.task_id == task_id,
                TaskApplication.applicant_id == booster1_id,
            )
        )
    ).all()
    assert len(rows) == 2

    # 3. Single-accepted guard blocks two ACCEPTED applications on the same task
    app1_reapply.status = ApplicationStatus.ACCEPTED.value
    await db_session.commit()

    app2_bad = TaskApplication(
        task_id=task_id,
        applicant_id=booster2_id,
        applicant_contact="wx:b2",
        pitch_message="试图并发双派",
        status=ApplicationStatus.ACCEPTED.value,
    )
    db_session.add(app2_bad)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # 4. Reopen releases accepted_guard (REJECTED) -> another booster can be ACCEPTED
    app1_reapply_db = await db_session.get(TaskApplication, app1_reapply_id)
    assert app1_reapply_db is not None
    app1_reapply_db.status = ApplicationStatus.REJECTED.value
    app1_reapply_db.close_reason = ApplicationCloseReason.TASK_REOPENED.value
    await db_session.commit()

    app2_ok = TaskApplication(
        task_id=task_id,
        applicant_id=booster2_id,
        applicant_contact="wx:b2",
        pitch_message="重开后合法中选",
        status=ApplicationStatus.ACCEPTED.value,
    )
    db_session.add(app2_ok)
    await db_session.commit()

    # 5. Reviews and reports DB-level uniqueness
    db_session.add(
        Review(
            task_id=task_id,
            reviewer_id=poster_id,
            reviewee_id=booster2_id,
            rating=ReviewRating.GOOD.value,
            comment="效率高👍",
        )
    )
    await db_session.commit()

    db_session.add(
        Review(
            task_id=task_id,
            reviewer_id=poster_id,
            reviewee_id=booster2_id,
            rating=ReviewRating.BAD.value,
            comment="重复评价应拦截",
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    db_session.add(Report(target_task_id=task_id, reporter_id=booster1_id, reason="测试举报"))
    await db_session.commit()

    db_session.add(Report(target_task_id=task_id, reporter_id=booster1_id, reason="重复举报"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_t0_3_readyz_returns_ok_on_live_mysql(
    mysql_test_engine: AsyncEngine,
    api_client: AsyncClient,
) -> None:
    async def _ping_test_mysql() -> tuple[bool, str | None]:
        from app.db.session import ping_db

        return await ping_db(mysql_test_engine)

    with patch("app.routers.health.ping_db", new=_ping_test_mysql):
        resp = await api_client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "status": "ready",
        "database": "ok",
        "database_dialect": "mysql",
        "detail": None,
    }
