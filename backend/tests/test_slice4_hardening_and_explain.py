"""Slice 4 acceptance tests (T4-1, T4-2, T4-3, T4-4):
- T4-1: Security response headers in dev and production modes
- T4-2: Production startup guardrails reject weak SECRET_KEY, DEBUG=True, wildcard CORS
- T4-3: Real MySQL 8.0 EXPLAIN verification on 6 high-frequency queries (zero full table scan)
- T4-4: End-to-end golden regression journey + zero credit-counter drift verification
"""

from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.enums import ReviewRating, TaskStatus, UserRole
from app.db.base import utc_now
from app.main import create_app
from app.models import GameOption, Report, Review, Task, TaskApplication, User
from scripts.reconcile_user_stats import compute_user_counter_drifts

# ---------------------------------------------------------------------------
# T4-1 & T4-2: Security Headers & Production Startup Guardrails
# ---------------------------------------------------------------------------


async def test_t4_1_security_headers_present_in_dev_and_production(
    api_client: AsyncClient,
) -> None:
    dev_resp = await api_client.get("/healthz")
    assert dev_resp.status_code == 200
    assert dev_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert dev_resp.headers["X-Frame-Options"] == "DENY"
    assert dev_resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in dev_resp.headers["Permissions-Policy"]

    prod_app = create_app(
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY="prod-super-strong-random-key-for-security-header-test",
            CONTACT_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
            CORS_ORIGINS=["https://boost.example.com"],
        )
    )
    transport = ASGITransport(app=prod_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as prod_client:
        prod_resp = await prod_client.get("/healthz")
    assert prod_resp.status_code == 200
    assert "max-age=31536000" in prod_resp.headers["Strict-Transport-Security"]
    assert "frame-ancestors 'none'" in prod_resp.headers["Content-Security-Policy"]


def test_t4_2_production_guardrails_reject_unsafe_config() -> None:
    with pytest.raises(RuntimeError, match="DEBUG"):
        create_app(
            Settings(
                APP_ENV="production",
                DEBUG=True,
                SECRET_KEY="prod-super-strong-random-key-for-guardrail-test",
                CORS_ORIGINS=["https://boost.example.com"],
            )
        )

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(
            Settings(
                APP_ENV="production",
                DEBUG=False,
                SECRET_KEY="dev-only-change-this-to-a-long-random-secret-key-min-32-chars",
                CORS_ORIGINS=["https://boost.example.com"],
            )
        )

    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        create_app(
            Settings(
                APP_ENV="production",
                DEBUG=False,
                SECRET_KEY="prod-super-strong-random-key-for-guardrail-test",
                CORS_ORIGINS=["*"],
            )
        )


# ---------------------------------------------------------------------------
# T4-3: Real MySQL 8.0 EXPLAIN Index Audit on 6 High-Frequency Queries
# ---------------------------------------------------------------------------


async def test_t4_3_mysql_explain_verifies_indexes_on_high_frequency_queries(
    db_session: AsyncSession,
) -> None:
    # Seed realistic dataset so MySQL 8.0 optimizer evaluates real index selectivity
    users = [User(username=f"exp_u{i}", nickname=f"用户{i}", password_hash="h") for i in range(6)]
    games = [
        GameOption(game_name="王者荣耀", server_name="微信区", sort_order=10),
        GameOption(game_name="王者荣耀", server_name="QQ区", sort_order=20),
        GameOption(game_name="无畏契约", server_name="国服", sort_order=30),
    ]
    db_session.add_all(users + games)
    await db_session.flush()

    base_time = utc_now() - timedelta(days=5)
    tasks: list[Task] = []
    for i in range(90):
        st = TaskStatus.OPEN.value if i % 3 == 0 else TaskStatus.COMPLETED.value
        vis = "VISIBLE" if i % 5 != 0 else "AUTO_HIDDEN"
        tasks.append(
            Task(
                poster_id=users[i % len(users)].id,
                game_option_id=games[i % len(games)].id,
                title=f"EXPLAIN索引测试任务 #{i}",
                description="用于验证 MySQL 8.0 索引命中与无全表扫描。",
                reward_note="50元",
                poster_contact="wx_explain",
                status=st,
                visibility=vis,
                created_at=base_time + timedelta(minutes=i),
                updated_at=base_time + timedelta(minutes=i),
            )
        )
    db_session.add_all(tasks)
    await db_session.flush()

    apps: list[TaskApplication] = []
    reviews: list[Review] = []
    reports: list[Report] = []
    for i in range(40):
        t = tasks[i]
        applicant = users[(i + 1) % len(users)]
        apps.append(
            TaskApplication(
                task_id=t.id,
                applicant_id=applicant.id,
                applicant_contact="wx_b",
                pitch_message="接单测试",
                created_at=base_time + timedelta(minutes=i),
            )
        )
        reviews.append(
            Review(
                task_id=t.id,
                reviewer_id=applicant.id,
                reviewee_id=t.poster_id,
                rating=ReviewRating.GOOD.value,
                comment="好评",
                created_at=base_time + timedelta(minutes=i),
            )
        )
        reports.append(
            Report(
                target_task_id=t.id,
                reporter_id=applicant.id,
                reason="索引测试举报记录",
                handle_status="PENDING" if i % 2 == 0 else "DISMISSED",
                created_at=base_time + timedelta(minutes=i),
            )
        )
    db_session.add_all(apps + reviews + reports)
    await db_session.commit()

    # Refresh InnoDB index cardinality statistics before running EXPLAIN
    for tbl in ("tasks", "task_applications", "reviews", "reports"):
        await db_session.execute(text(f"ANALYZE TABLE `{tbl}`"))

    target_user_id = users[0].id
    target_game_id = games[0].id

    queries: list[tuple[str, str, dict[str, object], set[str], bool]] = [
        (
            "Hall default recent OPEN",
            "EXPLAIN SELECT id FROM tasks WHERE visibility='VISIBLE' AND status='OPEN' "
            "ORDER BY created_at DESC LIMIT 20",
            {},
            {"ix_tasks_hall_recent"},
            True,
        ),
        (
            "Hall filtered by game_option_id",
            "EXPLAIN SELECT id FROM tasks WHERE visibility='VISIBLE' AND status='OPEN' "
            "AND game_option_id=:gid ORDER BY created_at DESC LIMIT 20",
            {"gid": target_game_id},
            {"ix_tasks_hall"},
            True,
        ),
        (
            "My posted tasks",
            "EXPLAIN SELECT id FROM tasks WHERE poster_id=:uid ORDER BY created_at DESC LIMIT 20",
            {"uid": target_user_id},
            {"ix_tasks_poster"},
            True,
        ),
        (
            "My applications",
            "EXPLAIN SELECT id FROM task_applications WHERE applicant_id=:uid "
            "ORDER BY created_at DESC LIMIT 20",
            {"uid": target_user_id},
            {"ix_app_applicant"},
            True,
        ),
        (
            "User public profile reviews",
            "EXPLAIN SELECT id FROM reviews WHERE reviewee_id=:uid "
            "ORDER BY created_at DESC LIMIT 10",
            {"uid": target_user_id},
            {"ix_reviews_reviewee"},
            True,
        ),
        (
            "Admin pending reports queue",
            "EXPLAIN SELECT id FROM reports WHERE handle_status='PENDING' "
            "ORDER BY created_at DESC LIMIT 20",
            {},
            {"ix_reports_status"},
            True,
        ),
    ]

    for label, sql, params, expected_keys, forbid_filesort in queries:
        row = (await db_session.execute(text(sql), params)).mappings().first()
        assert row is not None, f"{label}: EXPLAIN returned no row"
        access_type = str(row["type"])
        chosen_key = str(row["key"])
        extra = str(row["Extra"] or "")
        assert access_type != "ALL", f"{label}: full table scan detected ({dict(row)})"
        assert chosen_key in expected_keys, (
            f"{label}: expected index in {expected_keys}, got {chosen_key!r} ({dict(row)})"
        )
        if forbid_filesort:
            assert "Using filesort" not in extra, (
                f"{label}: unexpected Using filesort ({dict(row)})"
            )


# ---------------------------------------------------------------------------
# T4-4: Golden End-to-End Smoke Journey + Zero Counter Drift Reconciliation
# ---------------------------------------------------------------------------


async def test_t4_4_golden_e2e_journey_and_zero_reconcile_drift(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game = GameOption(game_name="英雄联盟", server_name="艾欧尼亚", sort_order=10)
    db_session.add(game)
    await db_session.commit()
    game_id = game.id

    invite = get_settings().DEFAULT_INVITE_CODE
    poster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "e2e_poster",
                "nickname": "黄金发单人",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    booster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "e2e_booster",
                "nickname": "黄金打手",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    admin = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "e2e_admin",
                "nickname": "黄金管理员",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    await db_session.execute(
        update(User).where(User.id == admin["user"]["id"]).values(role=UserRole.ADMIN.value)
    )
    await db_session.commit()

    p_hdr = {"Authorization": f"Bearer {poster['access_token']}"}
    b_hdr = {"Authorization": f"Bearer {booster['access_token']}"}
    a_hdr = {"Authorization": f"Bearer {admin['access_token']}"}

    # Publish -> Apply -> Withdraw -> Reapply -> Accept -> Unlock -> Complete -> Review -> Profile
    t = (
        await mysql_api_client.post(
            "/api/v1/tasks",
            headers=p_hdr,
            json={
                "game_option_id": game_id,
                "title": "艾欧尼亚翡翠冲钻石",
                "description": "纯手打要求稳健，晚上八点后可上号。",
                "reward_note": "180元打包",
                "poster_contact": "wx_e2e_p",
                "accepted_disclaimer": True,
            },
        )
    ).json()
    tid = t["id"]

    a1 = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/applications",
            headers=b_hdr,
            json={"applicant_contact": "wx_e2e_b1", "pitch_message": "峡谷宗师上单接单"},
        )
    ).json()
    assert (
        await mysql_api_client.post(f"/api/v1/applications/{a1['id']}/withdraw", headers=b_hdr)
    ).status_code == 200
    a2 = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/applications",
            headers=b_hdr,
            json={"applicant_contact": "wx_e2e_b2", "pitch_message": "重新申请，今晚即可开打"},
        )
    ).json()

    acc = await mysql_api_client.post(
        f"/api/v1/tasks/{tid}/accept", headers=p_hdr, json={"application_id": a2["id"]}
    )
    assert acc.status_code == 200
    assert acc.json()["matched_contact"] == {
        "poster_contact": "wx_e2e_p",
        "booster_contact": "wx_e2e_b2",
    }

    assert (
        await mysql_api_client.post(f"/api/v1/tasks/{tid}/complete", headers=p_hdr)
    ).status_code == 200
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/reviews",
            headers=p_hdr,
            json={"rating": ReviewRating.GOOD.value, "comment": "非常靠谱"},
        )
    ).status_code == 201
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/reviews",
            headers=b_hdr,
            json={"rating": ReviewRating.GOOD.value, "comment": "发单人爽快"},
        )
    ).status_code == 201

    rep = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/reports",
            headers=b_hdr,
            json={"reason": "验收测试流程模拟举报"},
        )
    ).json()
    assert (
        await mysql_api_client.post(
            f"/api/v1/admin/reports/{rep['id']}/dismiss",
            headers=a_hdr,
            json={"note": "E2E冒烟驳回"},
        )
    ).status_code == 200

    # Verify zero credit counter drift via reconcile script logic
    await db_session.rollback()
    drifts = await compute_user_counter_drifts(db_session, apply_fix=False)
    assert drifts == []
