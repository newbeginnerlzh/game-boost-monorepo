"""Slice 3 acceptance tests (T3-1, T3-2, T3-3, T3-4):
- T3-1: Bidirectional review guards, completed-count decoupling & zero-division-safe public profile
- T3-2: Anti-brigading reports (duplicate block, <24h account no auto-hide, 3 valid -> AUTO_HIDDEN)
- T3-3: Admin RBAC, report dismiss/restore, force-remove, ban cascade + counterparty warning, audit
- T3-4: Sliding-window rate limiting triggers 429 Too Many Requests with Retry-After header
"""

from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    AuditActorType,
    ErrorCode,
    ReportHandleStatus,
    ReviewRating,
    TaskStatus,
    TaskVisibility,
    UserRole,
)
from app.core.rate_limit import reset_rate_limiter
from app.db.base import utc_now
from app.models import AuditLog, GameOption, Task, TaskApplication, User


async def _register(
    client: AsyncClient,
    *,
    username: str,
    nickname: str,
    password: str = "StrongPass123!",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "nickname": nickname,
            "password": password,
            "invite_code": get_settings().DEFAULT_INVITE_CODE,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth(user_payload: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {user_payload['access_token']}"}


async def _seed_game(db_session: AsyncSession) -> int:
    game = GameOption(game_name="无畏契约", server_name="国服", sort_order=10)
    db_session.add(game)
    await db_session.commit()
    return game.id


async def _create_task(
    client: AsyncClient,
    headers: dict[str, str],
    game_option_id: int,
    *,
    title: str = "无畏契约超凡冲神话",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "game_option_id": game_option_id,
            "title": title,
            "description": "纯手打不掉分，沟通顺畅即可。",
            "reward_note": "200元",
            "poster_contact": "wx_s3_poster",
            "accepted_disclaimer": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# T3-1: Bidirectional Reviews & Zero-Division-Safe Public Profile
# ---------------------------------------------------------------------------


async def test_t3_1_bidirectional_reviews_and_public_credit_profile(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="r_poster", nickname="互评发单人")
    booster = await _register(mysql_api_client, username="r_booster", nickname="互评打手")
    outsider = await _register(mysql_api_client, username="r_outsider", nickname="吃瓜路人")

    # Zero-review user profile returns good_rate=None (no ZeroDivisionError)
    empty_profile = await mysql_api_client.get(f"/api/v1/users/{booster['user']['id']}/profile")
    assert empty_profile.status_code == 200
    assert empty_profile.json()["total_reviews"] == 0
    assert empty_profile.json()["good_rate"] is None

    task = await _create_task(mysql_api_client, _auth(poster), game_id)
    task_id = task["id"]

    # OPEN task review -> 409
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reviews",
            headers=_auth(poster),
            json={"rating": ReviewRating.GOOD.value, "comment": "未完成不能评"},
        )
    ).status_code == 409

    # Apply & Accept -> IN_PROGRESS review -> 409
    app_data = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/applications",
            headers=_auth(booster),
            json={"applicant_contact": "wx_r_b", "pitch_message": "赋能打手接单"},
        )
    ).json()
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/accept",
            headers=_auth(poster),
            json={"application_id": app_data["id"]},
        )
    ).status_code == 200
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reviews",
            headers=_auth(poster),
            json={"rating": ReviewRating.GOOD.value, "comment": "进行中不能评"},
        )
    ).status_code == 409

    # Complete task (settles completed_as_poster=1 & completed_as_booster=1)
    assert (
        await mysql_api_client.post(f"/api/v1/tasks/{task_id}/complete", headers=_auth(poster))
    ).status_code == 200

    # Outsider review -> 403
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reviews",
            headers=_auth(outsider),
            json={"rating": ReviewRating.BAD.value, "comment": "第三方恶意差评"},
        )
    ).status_code == 403

    # Poster reviews booster (GOOD) + duplicate rejected (409)
    r1 = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/reviews",
        headers=_auth(poster),
        json={"rating": ReviewRating.GOOD.value, "comment": "效率拉满，纯手打"},
    )
    assert r1.status_code == 201
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reviews",
            headers=_auth(poster),
            json={"rating": ReviewRating.BAD.value, "comment": "重复评价"},
        )
    ).status_code == 409

    # Booster reviews poster (BAD) + task detail reflects my_review_submitted & removes "review"
    r2 = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/reviews",
        headers=_auth(booster),
        json={"rating": ReviewRating.BAD.value, "comment": "沟通稍慢"},
    )
    assert r2.status_code == 201

    detail_after = (
        await mysql_api_client.get(f"/api/v1/tasks/{task_id}", headers=_auth(poster))
    ).json()
    assert detail_after["my_review_submitted"] is True
    assert "review" not in detail_after["allowed_actions"]
    assert len(detail_after["task_reviews"]) == 2

    # Verify profiles: completed counts stayed 1 (decoupled from reviews), rates accurate
    booster_prof = (
        await mysql_api_client.get(f"/api/v1/users/{booster['user']['id']}/profile")
    ).json()
    assert booster_prof["completed_as_booster"] == 1
    assert booster_prof["good_review_count"] == 1
    assert booster_prof["bad_review_count"] == 0
    assert booster_prof["good_rate"] == 100.0
    assert len(booster_prof["reviews"]) == 1

    poster_prof = (
        await mysql_api_client.get(f"/api/v1/users/{poster['user']['id']}/profile")
    ).json()
    assert poster_prof["completed_as_poster"] == 1
    assert poster_prof["good_review_count"] == 0
    assert poster_prof["bad_review_count"] == 1
    assert poster_prof["good_rate"] == 0.0

    # CANCELLED task review -> 409
    t_cancel = await _create_task(mysql_api_client, _auth(poster), game_id, title="取消后禁评测试")
    await mysql_api_client.post(f"/api/v1/tasks/{t_cancel['id']}/cancel", headers=_auth(poster))
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{t_cancel['id']}/reviews",
            headers=_auth(poster),
            json={"rating": ReviewRating.GOOD.value, "comment": "已取消不能评"},
        )
    ).status_code == 409


# ---------------------------------------------------------------------------
# T3-2: Anti-Brigading Reports & 24h Account-Age Auto-Hide Threshold
# ---------------------------------------------------------------------------


async def test_t3_2_anti_brigading_reports_and_auto_hide_threshold(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="rp_poster", nickname="被举报发单人")
    task = await _create_task(mysql_api_client, _auth(poster), game_id)
    task_id = task["id"]

    # Poster cannot report own task
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reports",
            headers=_auth(poster),
            json={"reason": "自己举报自己应该被拦截"},
        )
    ).status_code == 403

    # 3 brand-new accounts (< 24h old) report -> recorded, but MUST NOT trigger AUTO_HIDDEN
    new_users = [
        await _register(mysql_api_client, username=f"new_rep_{i}", nickname=f"新号{i}")
        for i in range(3)
    ]
    first_rep = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/reports",
        headers=_auth(new_users[0]),
        json={"reason": "疑似虚假广告信息测试"},
    )
    assert first_rep.status_code == 201
    assert first_rep.json()["reporter_account_age_ok"] is False
    assert first_rep.json()["auto_hidden_triggered"] is False

    # Same user reporting again -> 409
    dup_rep = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/reports",
        headers=_auth(new_users[0]),
        json={"reason": "同一用户重复刷举报"},
    )
    assert dup_rep.status_code == 409

    for u in new_users[1:]:
        r = await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reports",
            headers=_auth(u),
            json={"reason": "新注册账号批量举报尝试"},
        )
        assert r.status_code == 201
        assert r.json()["reporter_account_age_ok"] is False
        assert r.json()["auto_hidden_triggered"] is False

    # Task MUST still be VISIBLE in hall after 3 fresh-account reports
    hall_mid = (await mysql_api_client.get("/api/v1/tasks")).json()
    assert hall_mid["meta"]["total"] == 1

    # 3 aged accounts (>= 24h old) report -> 3rd report triggers AUTO_HIDDEN + SYSTEM audit log
    aged_users = [
        await _register(mysql_api_client, username=f"aged_rep_{i}", nickname=f"老号{i}")
        for i in range(3)
    ]
    aged_ids = [u["user"]["id"] for u in aged_users]
    await db_session.execute(
        update(User).where(User.id.in_(aged_ids)).values(created_at=utc_now() - timedelta(hours=48))
    )
    await db_session.commit()

    for idx, u in enumerate(aged_users):
        resp = await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/reports",
            headers=_auth(u),
            json={"reason": f"老用户有效举报第 {idx + 1} 条"},
        )
        assert resp.status_code == 201
        assert resp.json()["reporter_account_age_ok"] is True
        assert resp.json()["auto_hidden_triggered"] is (idx == 2)

    # Task immediately disappears from public hall
    hall_after = (await mysql_api_client.get("/api/v1/tasks")).json()
    assert hall_after["meta"]["total"] == 0

    await db_session.rollback()
    task_row = await db_session.get(Task, task_id)
    assert task_row is not None
    assert task_row.visibility == TaskVisibility.AUTO_HIDDEN.value

    audit_row = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "TASK_AUTO_HIDDEN",
            AuditLog.target_id == task_id,
        )
    )
    assert audit_row is not None
    assert audit_row.actor_type == AuditActorType.SYSTEM.value


# ---------------------------------------------------------------------------
# T3-3: Admin RBAC, Dismiss/Remove, Ban Cascade + Counterparty Warning & Audit
# ---------------------------------------------------------------------------


async def test_t3_3_admin_rbac_moderation_ban_cascade_and_audit_logs(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    admin = await _register(mysql_api_client, username="s3_admin", nickname="超管")
    bad_user = await _register(mysql_api_client, username="s3_bad", nickname="违规玩家")
    good_booster = await _register(mysql_api_client, username="s3_good", nickname="正常打手")

    await db_session.execute(
        update(User).where(User.id == admin["user"]["id"]).values(role=UserRole.ADMIN.value)
    )
    await db_session.commit()

    # Regular user blocked from ALL admin endpoints (403)
    for method, path in (
        ("GET", "/api/v1/admin/reports"),
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/audit-logs"),
        ("POST", f"/api/v1/admin/users/{bad_user['user']['id']}/ban"),
    ):
        resp = await mysql_api_client.request(method, path, headers=_auth(good_booster))
        assert resp.status_code == 403, f"{method} {path} should return 403"

    # Setup: bad_user posts 2 tasks (OPEN + IN_PROGRESS with good_booster)
    t_open = await _create_task(mysql_api_client, _auth(bad_user), game_id, title="待下架OPEN单")
    t_prog = await _create_task(
        mysql_api_client, _auth(bad_user), game_id, title="进行中IN_PROGRESS单"
    )

    # Report t_open and manually mark AUTO_HIDDEN to test admin dismiss -> restore VISIBLE
    rep = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{t_open['id']}/reports",
            headers=_auth(good_booster),
            json={"reason": "测试举报待管理员驳回"},
        )
    ).json()
    await db_session.execute(
        update(Task)
        .where(Task.id == t_open["id"])
        .values(visibility=TaskVisibility.AUTO_HIDDEN.value)
    )
    await db_session.commit()

    reports_list = (
        await mysql_api_client.get(
            "/api/v1/admin/reports",
            headers=_auth(admin),
            params={"handle_status": ReportHandleStatus.PENDING.value},
        )
    ).json()
    assert reports_list["meta"]["total"] == 1

    dismiss_resp = await mysql_api_client.post(
        f"/api/v1/admin/reports/{rep['id']}/dismiss",
        headers=_auth(admin),
        json={"note": "经核实为误报，恢复展示"},
    )
    assert dismiss_resp.status_code == 200
    await db_session.rollback()
    assert (await db_session.get(Task, t_open["id"])).visibility == TaskVisibility.VISIBLE.value

    # Make t_prog IN_PROGRESS with good_booster, and submit another OPEN task to force-remove
    app_prog = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{t_prog['id']}/applications",
            headers=_auth(good_booster),
            json={"applicant_contact": "wx_good_b", "pitch_message": "正常打手接单"},
        )
    ).json()
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{t_prog['id']}/accept",
            headers=_auth(bad_user),
            json={"application_id": app_prog["id"]},
        )
    ).status_code == 200

    t_rm = await _create_task(mysql_api_client, _auth(bad_user), game_id, title="管理员强删测试单")
    app_rm = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{t_rm['id']}/applications",
            headers=_auth(good_booster),
            json={"applicant_contact": "wx_good_b", "pitch_message": "申请即将被强删的单"},
        )
    ).json()
    rm_resp = await mysql_api_client.post(
        f"/api/v1/admin/tasks/{t_rm['id']}/remove",
        headers=_auth(admin),
        json={"note": "违规内容强制下架"},
    )
    assert rm_resp.status_code == 200
    await db_session.rollback()
    assert (await db_session.get(Task, t_rm["id"])).visibility == TaskVisibility.REMOVED.value
    app_rm_row = await db_session.get(TaskApplication, app_rm["id"])
    assert app_rm_row is not None
    assert app_rm_row.status == ApplicationStatus.REJECTED.value
    assert app_rm_row.close_reason == ApplicationCloseReason.ADMIN_REMOVED.value

    # Ban bad_user -> old JWT immediately 403, t_open cascades to REMOVED/CANCELLED,
    # and good_booster sees counterparty_is_banned=True on t_prog!
    ban_resp = await mysql_api_client.post(
        f"/api/v1/admin/users/{bad_user['user']['id']}/ban",
        headers=_auth(admin),
        json={"note": "核实诈骗风险封禁"},
    )
    assert ban_resp.status_code == 200

    revoked_me = await mysql_api_client.get("/api/v1/auth/me", headers=_auth(bad_user))
    assert revoked_me.status_code == 403
    assert revoked_me.json()["code"] == ErrorCode.ACCOUNT_BANNED.value

    await db_session.rollback()
    t_open_row = await db_session.get(Task, t_open["id"])
    assert t_open_row is not None
    assert t_open_row.visibility == TaskVisibility.REMOVED.value
    assert t_open_row.status == TaskStatus.CANCELLED.value

    prog_detail = (
        await mysql_api_client.get(f"/api/v1/tasks/{t_prog['id']}", headers=_auth(good_booster))
    ).json()
    assert prog_detail["counterparty_is_banned"] is True

    # Unban bad_user & check audit logs contain all actions
    unban_resp = await mysql_api_client.post(
        f"/api/v1/admin/users/{bad_user['user']['id']}/unban",
        headers=_auth(admin),
        json={"note": "申诉通过解封"},
    )
    assert unban_resp.status_code == 200

    relogin = await mysql_api_client.post(
        "/api/v1/auth/login",
        json={"username": "s3_bad", "password": "StrongPass123!"},
    )
    assert relogin.status_code == 200

    logs = (await mysql_api_client.get("/api/v1/admin/audit-logs", headers=_auth(admin))).json()
    actions = {item["action"] for item in logs["items"]}
    assert {"REPORT_DISMISSED", "TASK_FORCE_REMOVED", "USER_BANNED", "USER_UNBANNED"}.issubset(
        actions
    )


# ---------------------------------------------------------------------------
# T3-4: Rate Limiting Triggers 429 Too Many Requests + Retry-After Header
# ---------------------------------------------------------------------------


async def test_t3_4_rate_limiting_returns_429_on_burst_login_and_task_publish(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    settings = get_settings()
    game_id = await _seed_game(db_session)
    user = await _register(mysql_api_client, username="rl_user", nickname="限流测试号")

    # Burst login beyond RATE_LIMIT_LOGIN_PER_MIN
    reset_rate_limiter()
    last_resp = None
    for _ in range(settings.RATE_LIMIT_LOGIN_PER_MIN + 1):
        last_resp = await mysql_api_client.post(
            "/api/v1/auth/login",
            json={"username": "rl_user", "password": "WrongPassword!"},
        )
    assert last_resp is not None
    assert last_resp.status_code == 429
    assert last_resp.json()["code"] == ErrorCode.RATE_LIMITED.value
    assert "retry-after" in {k.lower() for k in last_resp.headers}

    # Burst task creation beyond RATE_LIMIT_TASK_CREATE_PER_MIN
    reset_rate_limiter()
    task_resp = None
    for i in range(settings.RATE_LIMIT_TASK_CREATE_PER_MIN + 1):
        task_resp = await mysql_api_client.post(
            "/api/v1/tasks",
            headers=_auth(user),
            json={
                "game_option_id": game_id,
                "title": f"限流发单测试任务第{i + 1}条",
                "description": "正常测试描述内容十个字以上。",
                "reward_note": "50元",
                "poster_contact": "wx_rl_test",
                "accepted_disclaimer": True,
            },
        )
    assert task_resp is not None
    assert task_resp.status_code == 429
    assert task_resp.json()["code"] == ErrorCode.RATE_LIMITED.value
