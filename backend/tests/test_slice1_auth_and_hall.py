"""Slice 1 acceptance tests (T1-1, T1-2, T1-3, T1-4): auth revocation, zero-leak hall & editing."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.content_filter import validate_public_task_text
from app.core.enums import ErrorCode, TaskStatus, TaskVisibility
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import GameOption, Task, User


def _collect_all_keys_and_strings(node: Any) -> tuple[set[str], list[str]]:
    keys: set[str] = set()
    strings: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            keys.add(str(k))
            sub_k, sub_s = _collect_all_keys_and_strings(v)
            keys.update(sub_k)
            strings.extend(sub_s)
    elif isinstance(node, list):
        for item in node:
            sub_k, sub_s = _collect_all_keys_and_strings(item)
            keys.update(sub_k)
            strings.extend(sub_s)
    elif isinstance(node, str):
        strings.append(node)
    return keys, strings


# ---------------------------------------------------------------------------
# Pure Unit Tests (Security & Content Filter — Always Run)
# ---------------------------------------------------------------------------


def test_password_hash_and_jwt_roundtrip() -> None:
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed)
    assert not verify_password("WrongPass123!", hashed)

    token = create_access_token(user_id=42, token_version=3, role="USER")
    payload = decode_access_token(token)
    assert payload["sub"] == "42"
    assert payload["ver"] == 3

    with pytest.raises(AppError) as exc_info:
        decode_access_token(token + "tampered")
    assert exc_info.value.status_code == 401


@pytest.mark.parametrize(
    ("title", "description", "reward_note"),
    [
        ("王者上分联系13812345678", "纯手打要求稳一点", "50元"),
        ("赛季冲分任务", "需要打手速度接单，加微信: my_wx_8888 详谈", "100元"),
        ("巅峰赛1800冲分", "要求国服打野，加VX abc12345 沟通", "80元"),
        ("英雄联盟代打", "企鹅 284910293 联系", "120元"),
        ("无畏契约定位赛", "只要能赢，开挂也无所谓", "60元"),
    ],
)
def test_content_filter_blocks_contact_leak_and_sensitive_terms(
    title: str, description: str, reward_note: str
) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_public_task_text(
            title=title,
            description=description,
            reward_note=reward_note,
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == ErrorCode.VALIDATION_ERROR


def test_content_filter_allows_normal_gaming_numbers() -> None:
    # Rank/Elo numbers like 20星 / 1800分 / 50元 must NOT trigger false positives
    validate_public_task_text(
        title="王者荣耀巅峰赛1800冲2100分",
        description="需要纯手打，胜率70%以上，每晚20点到24点可上号，2026赛季末冲刺。",
        reward_note="50元/100分，打完结清",
    )


async def test_public_config_endpoint(api_client: AsyncClient) -> None:
    resp = await api_client.get("/api/v1/meta/public-config")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body["invite_code_required"], bool)
    assert isinstance(body["turnstile_enabled"], bool)


# ---------------------------------------------------------------------------
# Live MySQL 8.0 API Acceptance Tests (T1-1 ~ T1-4)
# ---------------------------------------------------------------------------


async def _register_helper(
    client: AsyncClient,
    *,
    username: str,
    nickname: str,
    password: str = "Pass12345!",
    invite_code: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    code = settings.DEFAULT_INVITE_CODE if invite_code is None else invite_code
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "nickname": nickname,
            "password": password,
            "invite_code": code,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_games(db_session: AsyncSession) -> list[GameOption]:
    g1 = GameOption(game_name="王者荣耀", server_name="微信区", sort_order=10)
    g2 = GameOption(game_name="王者荣耀", server_name="QQ区", sort_order=20)
    g3 = GameOption(game_name="无畏契约", server_name="国服", sort_order=30)
    db_session.add_all([g1, g2, g3])
    await db_session.commit()
    return [g1, g2, g3]


async def test_t1_1_register_login_and_immediate_token_revocation(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    settings = get_settings()
    games = await _seed_games(db_session)
    game_id = games[0].id

    # Invite code rejection when enabled
    if settings.INVITE_CODE_REQUIRED:
        bad_inv = await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "badinv_user",
                "nickname": "无码用户",
                "password": "Password123!",
                "invite_code": "WRONG-CODE",
            },
        )
        assert bad_inv.status_code == 403

    # Register & duplicate check
    reg_data = await _register_helper(mysql_api_client, username="Alice_01", nickname="艾莉丝")
    token = reg_data["access_token"]
    user_id = reg_data["user"]["id"]
    assert reg_data["user"]["username"] == "alice_01"

    dup = await mysql_api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice_01",
            "nickname": "重名",
            "password": "Password123!",
            "invite_code": settings.DEFAULT_INVITE_CODE,
        },
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == ErrorCode.DUPLICATE_RESOURCE.value

    # Login wrong password & valid password
    bad_login = await mysql_api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice_01", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    ok_login = await mysql_api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice_01", "password": "Pass12345!"},
    )
    assert ok_login.status_code == 200
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = await mysql_api_client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_id

    # T1-1a: Incrementing token_version immediately invalidates unexpired JWT
    await db_session.execute(
        update(User).where(User.id == user_id).values(token_version=User.token_version + 1)
    )
    await db_session.commit()

    revoked_me = await mysql_api_client.get("/api/v1/auth/me", headers=headers)
    assert revoked_me.status_code == 401

    # Re-login gets fresh token with new token_version
    fresh_login = await mysql_api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice_01", "password": "Pass12345!"},
    )
    assert fresh_login.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {fresh_login.json()['access_token']}"}
    assert (await mysql_api_client.get("/api/v1/auth/me", headers=fresh_headers)).status_code == 200

    # T1-1b: Banning user immediately revokes active JWT on /auth/me & POST /tasks and blocks login
    await db_session.execute(update(User).where(User.id == user_id).values(is_banned=True))
    await db_session.commit()

    banned_me = await mysql_api_client.get("/api/v1/auth/me", headers=fresh_headers)
    assert banned_me.status_code == 403
    assert banned_me.json()["code"] == ErrorCode.ACCOUNT_BANNED.value

    banned_post = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=fresh_headers,
        json={
            "game_option_id": game_id,
            "title": "封禁用户发单测试",
            "description": "这条任务绝不应被允许发布成功",
            "reward_note": "50元",
            "poster_contact": "wx_banned_test",
            "accepted_disclaimer": True,
        },
    )
    assert banned_post.status_code == 403
    assert banned_post.json()["code"] == ErrorCode.ACCOUNT_BANNED.value

    banned_login = await mysql_api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice_01", "password": "Pass12345!"},
    )
    assert banned_login.status_code == 403
    assert banned_login.json()["code"] == ErrorCode.ACCOUNT_BANNED.value


async def test_t1_2_public_hall_and_detail_never_leak_contact_or_hidden_tasks(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    games = await _seed_games(db_session)
    game_id = games[0].id
    poster = await _register_helper(mysql_api_client, username="poster_leak", nickname="保密发单人")
    stranger = await _register_helper(mysql_api_client, username="stranger_leak", nickname="路人甲")
    poster_headers = {"Authorization": f"Bearer {poster['access_token']}"}
    stranger_headers = {"Authorization": f"Bearer {stranger['access_token']}"}

    secret_contact = "wx_super_secret_998877"
    create_resp = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=poster_headers,
        json={
            "game_option_id": game_id,
            "title": "赛季末稳上王者20星",
            "description": "纯手打需求，要求稳定不掉星，时间充裕。",
            "reward_note": "60元/星",
            "poster_contact": secret_contact,
            "accepted_disclaimer": True,
        },
    )
    assert create_resp.status_code == 201
    task_id = create_resp.json()["id"]

    # Insert an AUTO_HIDDEN and a REMOVED task directly to verify hall excludes them
    hidden_task = Task(
        poster_id=poster["user"]["id"],
        game_option_id=game_id,
        title="被自动折叠的任务",
        description="不应出现在公开大厅中",
        reward_note="30元",
        poster_contact="wx_hidden_secret",
        status=TaskStatus.OPEN.value,
        visibility=TaskVisibility.AUTO_HIDDEN.value,
    )
    removed_task = Task(
        poster_id=poster["user"]["id"],
        game_option_id=game_id,
        title="管理员强制下架的任务",
        description="同样不应出现在公开大厅中",
        reward_note="30元",
        poster_contact="wx_removed_secret",
        status=TaskStatus.OPEN.value,
        visibility=TaskVisibility.REMOVED.value,
    )
    db_session.add_all([hidden_task, removed_task])
    await db_session.commit()
    hidden_task_id = hidden_task.id

    # T1-2: Recursively inspect GET /tasks and GET /tasks/{id} for contact keys or secret string
    hall_resp = await mysql_api_client.get("/api/v1/tasks")
    assert hall_resp.status_code == 200
    assert secret_contact not in hall_resp.text
    hall_json = hall_resp.json()
    assert hall_json["meta"]["total"] == 1
    assert hall_json["items"][0]["id"] == task_id
    keys, strings = _collect_all_keys_and_strings(hall_json)
    assert "poster_contact" not in keys
    assert all(secret_contact not in s for s in strings)

    detail_guest = await mysql_api_client.get(f"/api/v1/tasks/{task_id}")
    assert detail_guest.status_code == 200
    assert secret_contact not in detail_guest.text
    assert detail_guest.json()["viewer_role"] == "GUEST"
    assert detail_guest.json()["matched_contact"] is None

    detail_stranger = await mysql_api_client.get(
        f"/api/v1/tasks/{task_id}", headers=stranger_headers
    )
    assert detail_stranger.status_code == 200
    assert secret_contact not in detail_stranger.text
    assert detail_stranger.json()["viewer_role"] == "STRANGER"
    assert detail_stranger.json()["matched_contact"] is None

    # Hidden task must return 404 to stranger/guest
    assert (
        await mysql_api_client.get(f"/api/v1/tasks/{hidden_task_id}", headers=stranger_headers)
    ).status_code == 404


async def test_t1_3_content_filter_disclaimer_and_edit_state_guards(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    games = await _seed_games(db_session)
    game_id = games[0].id
    poster = await _register_helper(mysql_api_client, username="poster_guard", nickname="发单人A")
    other = await _register_helper(mysql_api_client, username="other_guard", nickname="其他用户B")
    poster_headers = {"Authorization": f"Bearer {poster['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    # Disclaimer must be accepted
    no_disclaimer = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=poster_headers,
        json={
            "game_option_id": game_id,
            "title": "未勾选免责声明测试",
            "description": "正常任务描述内容十个字以上",
            "reward_note": "50元",
            "poster_contact": "wx_ok_123",
            "accepted_disclaimer": False,
        },
    )
    assert no_disclaimer.status_code == 422

    # Contact bypass in description rejected with 400
    phone_bypass = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=poster_headers,
        json={
            "game_option_id": game_id,
            "title": "急单冲星任务",
            "description": "打手直接联系我手机号13987654321马上开打",
            "reward_note": "50元",
            "poster_contact": "wx_ok_123",
            "accepted_disclaimer": True,
        },
    )
    assert phone_bypass.status_code == 400
    assert phone_bypass.json()["code"] == ErrorCode.VALIDATION_ERROR.value

    # Create valid task
    created = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=poster_headers,
        json={
            "game_option_id": game_id,
            "title": "合法任务标题测试",
            "description": "合法任务描述内容，要求纯手打，时间充裕。",
            "reward_note": "80元",
            "poster_contact": "wx_poster_guard",
            "accepted_disclaimer": True,
        },
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    # Non-poster cannot fetch edit draft or PATCH
    assert (
        await mysql_api_client.get(f"/api/v1/tasks/{task_id}/edit-draft", headers=other_headers)
    ).status_code == 403
    assert (
        await mysql_api_client.patch(
            f"/api/v1/tasks/{task_id}",
            headers=other_headers,
            json={"title": "越权篡改任务标题"},
        )
    ).status_code == 403

    # Non-OPEN task cannot be edited (409 Conflict)
    await db_session.execute(
        update(Task).where(Task.id == task_id).values(status=TaskStatus.IN_PROGRESS.value)
    )
    await db_session.commit()

    locked_edit = await mysql_api_client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=poster_headers,
        json={"reward_note": "1元（试图接单后压价）"},
    )
    assert locked_edit.status_code == 409
    assert locked_edit.json()["code"] == ErrorCode.INVALID_STATE_TRANSITION.value


async def test_t1_4_end_to_end_hall_filters_pagination_and_edit_flow(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    games = await _seed_games(db_session)
    wz_wx_id, wz_qq_id, val_cn_id = games[0].id, games[1].id, games[2].id

    # Games dictionary endpoint
    games_resp = await mysql_api_client.get("/api/v1/games")
    assert games_resp.status_code == 200
    assert len(games_resp.json()) == 3

    poster = await _register_helper(mysql_api_client, username="poster_e2e", nickname="闭环测试者")
    headers = {"Authorization": f"Bearer {poster['access_token']}"}

    # Publish 3 tasks across games/servers
    t1 = (
        await mysql_api_client.post(
            "/api/v1/tasks",
            headers=headers,
            json={
                "game_option_id": wz_wx_id,
                "title": "王者微信区冲荣耀50星",
                "description": "打野位优先，胜率高者优先安排。",
                "reward_note": "300元打包",
                "poster_contact": "wx_e2e_1",
                "accepted_disclaimer": True,
            },
        )
    ).json()
    await mysql_api_client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "game_option_id": wz_qq_id,
            "title": "王者QQ区巅峰1800",
            "description": "需要中单法王，每天可打四小时。",
            "reward_note": "180元",
            "poster_contact": "qq_e2e_2",
            "accepted_disclaimer": True,
        },
    )
    await mysql_api_client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "game_option_id": val_cn_id,
            "title": "无畏契约国服超凡上赋能",
            "description": "决斗位枪刚即可，拒绝任何科技。",
            "reward_note": "500元",
            "poster_contact": "wx_e2e_3",
            "accepted_disclaimer": True,
        },
    )

    # Filter by game_name
    by_game = (await mysql_api_client.get("/api/v1/tasks", params={"game_name": "王者荣耀"})).json()
    assert by_game["meta"]["total"] == 2

    # Filter by specific game_option_id
    by_srv = (
        await mysql_api_client.get("/api/v1/tasks", params={"game_option_id": val_cn_id})
    ).json()
    assert by_srv["meta"]["total"] == 1
    assert by_srv["items"][0]["game_name"] == "无畏契约"

    # Filter by keyword
    by_kw = (await mysql_api_client.get("/api/v1/tasks", params={"keyword": "中单法王"})).json()
    assert by_kw["meta"]["total"] == 1

    # Pagination
    p1 = (await mysql_api_client.get("/api/v1/tasks", params={"page": 1, "page_size": 2})).json()
    p2 = (await mysql_api_client.get("/api/v1/tasks", params={"page": 2, "page_size": 2})).json()
    assert p1["meta"]["total"] == 3
    assert len(p1["items"]) == 2
    assert len(p2["items"]) == 1

    # Fetch edit-draft & update task 1
    draft_resp = await mysql_api_client.get(f"/api/v1/tasks/{t1['id']}/edit-draft", headers=headers)
    assert draft_resp.status_code == 200
    assert draft_resp.json()["poster_contact"] == "wx_e2e_1"

    patch_resp = await mysql_api_client.patch(
        f"/api/v1/tasks/{t1['id']}",
        headers=headers,
        json={"title": "王者微信区冲荣耀60星（已加价）", "reward_note": "380元打包"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "王者微信区冲荣耀60星（已加价）"
    assert patch_resp.json()["reward_note"] == "380元打包"
    assert "poster_contact" not in patch_resp.json()
