"""Slice 2 acceptance tests (T2-1, T2-2, T2-3, T2-4):
- T2-1: 10-way real MySQL InnoDB concurrent accept_application stress test
- T2-2: Cross-table TOCTOU race between accept_application and withdraw_application
- T2-3: Full 5-role x 4-status (20 combinations) + ADMIN contact masking & IDOR matrix
- T2-4: Full lifecycle (apply/withdraw/reapply, reopen <= 2, complete settlement, cancel, /me/*)
"""

import asyncio
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    TaskStatus,
    UserRole,
)
from app.models import GameOption, Task, TaskApplication, User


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
    game = GameOption(game_name="王者荣耀", server_name="微信区", sort_order=10)
    db_session.add(game)
    await db_session.commit()
    return game.id


async def _create_task(
    client: AsyncClient,
    headers: dict[str, str],
    game_option_id: int,
    *,
    title: str = "赛季末冲王者20星",
    poster_contact: str = "POSTER_SECRET_WX_9001",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "game_option_id": game_option_id,
            "title": title,
            "description": "纯手打要求稳定不掉星，每天晚上可上号。",
            "reward_note": "60元/星",
            "poster_contact": poster_contact,
            "accepted_disclaimer": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _apply(
    client: AsyncClient,
    headers: dict[str, str],
    task_id: int,
    *,
    contact: str,
    pitch: str = "国服打野在榜，纯手打效率高。",
) -> dict[str, Any]:
    resp = await client.post(
        f"/api/v1/tasks/{task_id}/applications",
        headers=headers,
        json={"applicant_contact": contact, "pitch_message": pitch},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# T2-1: 10-way Real MySQL Concurrent Accept Stress Test
# ---------------------------------------------------------------------------


async def test_t2_1_concurrent_10_way_accept_exactly_one_wins(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="t21_poster", nickname="并发测试发单人")
    task = await _create_task(mysql_api_client, _auth(poster), game_id)
    task_id = task["id"]

    app_ids: list[int] = []
    for idx in range(10):
        booster = await _register(
            mysql_api_client,
            username=f"t21_b{idx}",
            nickname=f"打手{idx}号",
        )
        app_data = await _apply(
            mysql_api_client,
            _auth(booster),
            task_id,
            contact=f"BOOSTER_SECRET_{idx}",
        )
        app_ids.append(app_data["id"])

    # Fire 10 concurrent accept requests targeting 10 distinct applications
    responses = await asyncio.gather(
        *[
            mysql_api_client.post(
                f"/api/v1/tasks/{task_id}/accept",
                headers=_auth(poster),
                json={"application_id": app_id},
            )
            for app_id in app_ids
        ]
    )

    codes = [r.status_code for r in responses]
    assert codes.count(200) == 1, f"Expected exactly one 200, got: {codes}"
    assert codes.count(409) == 9, f"Expected exactly nine 409s, got: {codes}"

    # Verify DB invariants strictly hold after concurrent storm
    db_session.expire_all()
    task_row = await db_session.get(Task, task_id)
    assert task_row is not None
    assert task_row.status == TaskStatus.IN_PROGRESS.value
    assert task_row.matched_application_id in app_ids
    assert task_row.accepted_booster_id is not None

    apps = (
        await db_session.scalars(select(TaskApplication).where(TaskApplication.task_id == task_id))
    ).all()
    accepted = [a for a in apps if a.status == ApplicationStatus.ACCEPTED.value]
    rejected = [a for a in apps if a.status == ApplicationStatus.REJECTED.value]
    assert len(accepted) == 1
    assert accepted[0].id == task_row.matched_application_id
    assert accepted[0].applicant_id == task_row.accepted_booster_id
    assert len(rejected) == 9
    assert all(a.close_reason == ApplicationCloseReason.OTHER_SELECTED.value for a in rejected)


# ---------------------------------------------------------------------------
# T2-2: Cross-Table TOCTOU Race Test (Accept vs Withdraw)
# ---------------------------------------------------------------------------


async def test_t2_2_toctou_race_accept_vs_withdraw_never_tears_state(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="t22_poster", nickname="竞态发单人")
    booster = await _register(mysql_api_client, username="t22_booster", nickname="竞态打手")

    for round_idx in range(6):
        task = await _create_task(
            mysql_api_client,
            _auth(poster),
            game_id,
            title=f"跨表竞态测试第{round_idx + 1}轮",
        )
        task_id = task["id"]
        app_data = await _apply(
            mysql_api_client,
            _auth(booster),
            task_id,
            contact=f"RACE_BOOSTER_{round_idx}",
        )
        app_id = app_data["id"]

        accept_resp, withdraw_resp = await asyncio.gather(
            mysql_api_client.post(
                f"/api/v1/tasks/{task_id}/accept",
                headers=_auth(poster),
                json={"application_id": app_id},
            ),
            mysql_api_client.post(
                f"/api/v1/applications/{app_id}/withdraw",
                headers=_auth(booster),
            ),
        )

        # Must serialize cleanly without 500 or InnoDB deadlock
        assert {accept_resp.status_code, withdraw_resp.status_code} == {200, 409}, (
            f"Round {round_idx}: accept={accept_resp.status_code}, "
            f"withdraw={withdraw_resp.status_code}"
        )

        # End any prior REPEATABLE READ snapshot on db_session so newly committed rows are visible
        await db_session.rollback()
        task_row = await db_session.get(Task, task_id)
        app_row = await db_session.get(TaskApplication, app_id)
        assert task_row is not None and app_row is not None

        if accept_resp.status_code == 200:
            assert task_row.status == TaskStatus.IN_PROGRESS.value
            assert task_row.matched_application_id == app_id
            assert app_row.status == ApplicationStatus.ACCEPTED.value
        else:
            assert task_row.status == TaskStatus.OPEN.value
            assert task_row.matched_application_id is None
            assert task_row.accepted_booster_id is None
            assert app_row.status == ApplicationStatus.WITHDRAWN.value


# ---------------------------------------------------------------------------
# T2-3: 5 Roles x 4 Statuses (20 Combinations) + ADMIN Contact Masking & IDOR
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "target_status",
    [
        TaskStatus.OPEN,
        TaskStatus.IN_PROGRESS,
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
    ],
)
async def test_t2_3_role_x_status_contact_masking_and_idor_matrix(
    target_status: TaskStatus,
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="m_poster", nickname="矩阵发单人")
    booster_win = await _register(mysql_api_client, username="m_bwin", nickname="中选打手")
    booster_lose = await _register(mysql_api_client, username="m_blose", nickname="未中选申请者")
    stranger = await _register(mysql_api_client, username="m_stranger", nickname="陌生玩家")
    admin_user = await _register(mysql_api_client, username="m_admin", nickname="矩阵管理员")

    await db_session.execute(
        update(User).where(User.id == admin_user["user"]["id"]).values(role=UserRole.ADMIN.value)
    )
    await db_session.commit()

    poster_secret = "SECRET_POSTER_CONTACT_7788"
    win_secret = "SECRET_WINNER_CONTACT_6655"
    lose_secret = "SECRET_LOSER_CONTACT_4433"

    task = await _create_task(
        mysql_api_client,
        _auth(poster),
        game_id,
        poster_contact=poster_secret,
    )
    task_id = task["id"]
    win_app = await _apply(mysql_api_client, _auth(booster_win), task_id, contact=win_secret)
    await _apply(mysql_api_client, _auth(booster_lose), task_id, contact=lose_secret)

    # Drive task into the parameterized target_status via real API endpoints
    if target_status in (TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED, TaskStatus.CANCELLED):
        acc = await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/accept",
            headers=_auth(poster),
            json={"application_id": win_app["id"]},
        )
        assert acc.status_code == 200
    if target_status == TaskStatus.COMPLETED:
        comp = await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/complete", headers=_auth(poster)
        )
        assert comp.status_code == 200
    elif target_status == TaskStatus.CANCELLED:
        canc = await mysql_api_client.post(f"/api/v1/tasks/{task_id}/cancel", headers=_auth(poster))
        assert canc.status_code == 200

    # Check GET /tasks/{id}/applications IDOR & zero contact exposure
    assert (await mysql_api_client.get(f"/api/v1/tasks/{task_id}/applications")).status_code == 401
    for forbidden_user in (stranger, booster_lose, booster_win):
        r_apps = await mysql_api_client.get(
            f"/api/v1/tasks/{task_id}/applications", headers=_auth(forbidden_user)
        )
        assert r_apps.status_code == 403

    poster_apps = await mysql_api_client.get(
        f"/api/v1/tasks/{task_id}/applications", headers=_auth(poster)
    )
    assert poster_apps.status_code == 200
    assert win_secret not in poster_apps.text
    assert lose_secret not in poster_apps.text
    assert "applicant_contact" not in poster_apps.text

    # Evaluate all 6 viewer perspectives on GET /tasks/{id}
    viewers: list[tuple[str, dict[str, str] | None]] = [
        ("GUEST", None),
        ("STRANGER", _auth(stranger)),
        ("UNSELECTED", _auth(booster_lose)),
        ("MATCHED_BOOSTER", _auth(booster_win)),
        ("POSTER", _auth(poster)),
        ("ADMIN", _auth(admin_user)),
    ]

    for label, hdrs in viewers:
        resp = await mysql_api_client.get(f"/api/v1/tasks/{task_id}", headers=hdrs)
        assert resp.status_code == 200, f"{label} @ {target_status}: {resp.text}"
        body = resp.json()

        # Loser's secret contact must NEVER leak to anyone
        assert lose_secret not in resp.text

        should_unlock = target_status in (
            TaskStatus.IN_PROGRESS,
            TaskStatus.COMPLETED,
        ) and label in ("POSTER", "MATCHED_BOOSTER")

        if should_unlock:
            assert body["matched_contact"] == {
                "poster_contact": poster_secret,
                "booster_contact": win_secret,
            }
            assert "view_contact" in body["allowed_actions"]
        else:
            assert body["matched_contact"] is None, f"Leak for {label} @ {target_status}"
            assert poster_secret not in resp.text, f"Poster contact leaked to {label}"
            assert win_secret not in resp.text, f"Winner contact leaked to {label}"
            assert "view_contact" not in body["allowed_actions"]


# ---------------------------------------------------------------------------
# T2-4: Lifecycle (Withdraw/Reapply, Reopen Limit=2, Complete Settlement, Cancel, /me/*)
# ---------------------------------------------------------------------------


async def test_t2_4_full_lifecycle_reopen_limit_complete_settlement_and_me_apis(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game_id = await _seed_game(db_session)
    poster = await _register(mysql_api_client, username="lc_poster", nickname="流程发单人")
    b1 = await _register(mysql_api_client, username="lc_b1", nickname="打手一号")
    b2 = await _register(mysql_api_client, username="lc_b2", nickname="打手二号")

    task = await _create_task(mysql_api_client, _auth(poster), game_id)
    task_id = task["id"]

    # Self-apply blocked
    self_apply = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/applications",
        headers=_auth(poster),
        json={"applicant_contact": "wx_self", "pitch_message": "自己接自己单"},
    )
    assert self_apply.status_code == 403

    # Apply -> duplicate blocked -> withdraw -> reapply succeeds (2 historical rows kept)
    a1 = await _apply(mysql_api_client, _auth(b1), task_id, contact="wx_b1_v1")
    dup = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/applications",
        headers=_auth(b1),
        json={"applicant_contact": "wx_b1_dup", "pitch_message": "重复申请拦截"},
    )
    assert dup.status_code == 409

    # Non-applicant cannot withdraw someone else's application
    assert (
        await mysql_api_client.post(f"/api/v1/applications/{a1['id']}/withdraw", headers=_auth(b2))
    ).status_code == 403

    wd = await mysql_api_client.post(f"/api/v1/applications/{a1['id']}/withdraw", headers=_auth(b1))
    assert wd.status_code == 200
    assert wd.json()["status"] == ApplicationStatus.WITHDRAWN.value

    a1_re = await _apply(mysql_api_client, _auth(b1), task_id, contact="wx_b1_v2")
    a2 = await _apply(mysql_api_client, _auth(b2), task_id, contact="wx_b2_v1")

    # /me/tasks shows 2 pending applications for poster
    me_tasks = (await mysql_api_client.get("/api/v1/me/tasks", headers=_auth(poster))).json()
    assert me_tasks["meta"]["total"] == 1
    assert me_tasks["items"][0]["pending_application_count"] == 2

    # Round 1: accept b1 -> reopen (reopen_count=1); previously rejected b2 can reapply!
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/accept",
            headers=_auth(poster),
            json={"application_id": a1_re["id"]},
        )
    ).status_code == 200
    ro1 = await mysql_api_client.post(f"/api/v1/tasks/{task_id}/reopen", headers=_auth(poster))
    assert ro1.status_code == 200
    assert ro1.json()["task"]["status"] == TaskStatus.OPEN.value
    assert ro1.json()["task"]["reopen_count"] == 1
    assert ro1.json()["matched_contact"] is None

    # Rejected b2 reapplies cleanly after reopen
    a2_re = await _apply(mysql_api_client, _auth(b2), task_id, contact="wx_b2_v2")
    assert a2_re["id"] != a2["id"]

    # Round 2: accept b2 -> reopen (reopen_count=2)
    assert (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task_id}/accept",
            headers=_auth(poster),
            json={"application_id": a2_re["id"]},
        )
    ).status_code == 200
    ro2 = await mysql_api_client.post(f"/api/v1/tasks/{task_id}/reopen", headers=_auth(poster))
    assert ro2.status_code == 200
    assert ro2.json()["task"]["reopen_count"] == 2

    # Round 3: accept b2 again -> 3rd reopen MUST fail with 409 (max 2)
    a2_r3 = await _apply(mysql_api_client, _auth(b2), task_id, contact="wx_b2_v3")
    acc3 = await mysql_api_client.post(
        f"/api/v1/tasks/{task_id}/accept",
        headers=_auth(poster),
        json={"application_id": a2_r3["id"]},
    )
    assert acc3.status_code == 200
    assert "reopen" not in acc3.json()["allowed_actions"]

    ro3 = await mysql_api_client.post(f"/api/v1/tasks/{task_id}/reopen", headers=_auth(poster))
    assert ro3.status_code == 409

    # Non-poster cannot complete task
    assert (
        await mysql_api_client.post(f"/api/v1/tasks/{task_id}/complete", headers=_auth(b2))
    ).status_code == 403

    # Complete task settles completed_as_poster & completed_as_booster ONCE
    comp = await mysql_api_client.post(f"/api/v1/tasks/{task_id}/complete", headers=_auth(poster))
    assert comp.status_code == 200
    assert comp.json()["task"]["status"] == TaskStatus.COMPLETED.value
    assert comp.json()["matched_contact"] is not None

    # Repeat complete returns 409 and does NOT double-increment counters
    assert (
        await mysql_api_client.post(f"/api/v1/tasks/{task_id}/complete", headers=_auth(poster))
    ).status_code == 409

    poster_me = (await mysql_api_client.get("/api/v1/auth/me", headers=_auth(poster))).json()
    b2_me = (await mysql_api_client.get("/api/v1/auth/me", headers=_auth(b2))).json()
    assert poster_me["completed_as_poster"] == 1
    assert b2_me["completed_as_booster"] == 1

    # /me/applications returns b2's full historical application trail
    b2_apps = (await mysql_api_client.get("/api/v1/me/applications", headers=_auth(b2))).json()
    assert b2_apps["meta"]["total"] == 3
    assert b2_apps["items"][0]["status"] == ApplicationStatus.ACCEPTED.value

    # Verify cancel from OPEN closes PENDING applications with TASK_CANCELLED
    t_cancel = await _create_task(mysql_api_client, _auth(poster), game_id, title="待取消任务测试")
    pending_app = await _apply(mysql_api_client, _auth(b1), t_cancel["id"], contact="wx_b1_c")
    canc_resp = await mysql_api_client.post(
        f"/api/v1/tasks/{t_cancel['id']}/cancel", headers=_auth(poster)
    )
    assert canc_resp.status_code == 200
    assert canc_resp.json()["task"]["status"] == TaskStatus.CANCELLED.value
    assert (
        await mysql_api_client.post(f"/api/v1/tasks/{t_cancel['id']}/cancel", headers=_auth(poster))
    ).status_code == 409

    db_session.expire_all()
    closed_app = await db_session.get(TaskApplication, pending_app["id"])
    assert closed_app is not None
    assert closed_app.status == ApplicationStatus.REJECTED.value
    assert closed_app.close_reason == ApplicationCloseReason.TASK_CANCELLED.value
