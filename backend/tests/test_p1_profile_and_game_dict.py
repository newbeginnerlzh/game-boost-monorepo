"""P1 Buffer acceptance tests:
- P1-1: Update nickname (content-filtered) & change password (bumps token_version, revokes old JWT)
- P1-2: Admin game_options Web CRUD (create, dup block, toggle active, delete guard, audit)
"""

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.enums import ErrorCode, UserRole
from app.models import User


async def _register(
    client: AsyncClient,
    *,
    username: str,
    nickname: str,
    password: str = "OldPass123!",
) -> dict:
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


async def test_p1_1_nickname_and_password_change_revokes_old_tokens(
    mysql_api_client: AsyncClient,
) -> None:
    user = await _register(mysql_api_client, username="p1_user", nickname="原始昵称")
    old_headers = {"Authorization": f"Bearer {user['access_token']}"}

    # Nickname blocked if containing phone / sensitive words
    bad_nick = await mysql_api_client.patch(
        "/api/v1/auth/me/nickname",
        headers=old_headers,
        json={"nickname": "联系13812345678"},
    )
    assert bad_nick.status_code == 400

    # Valid nickname update
    ok_nick = await mysql_api_client.patch(
        "/api/v1/auth/me/nickname",
        headers=old_headers,
        json={"nickname": "国服新昵称✨"},
    )
    assert ok_nick.status_code == 200
    assert ok_nick.json()["nickname"] == "国服新昵称✨"

    # Wrong current password -> 400 (must NOT return 401 and wipe valid frontend session)
    wrong_pw = await mysql_api_client.post(
        "/api/v1/auth/me/change-password",
        headers=old_headers,
        json={"current_password": "NotMyPassword!", "new_password": "NewPass456!"},
    )
    assert wrong_pw.status_code == 400

    # Same password -> 400
    same_pw = await mysql_api_client.post(
        "/api/v1/auth/me/change-password",
        headers=old_headers,
        json={"current_password": "OldPass123!", "new_password": "OldPass123!"},
    )
    assert same_pw.status_code == 400

    # Valid password change returns fresh token & immediately revokes old token
    chg = await mysql_api_client.post(
        "/api/v1/auth/me/change-password",
        headers=old_headers,
        json={"current_password": "OldPass123!", "new_password": "NewPass456!"},
    )
    assert chg.status_code == 200
    new_headers = {"Authorization": f"Bearer {chg.json()['access_token']}"}

    assert (await mysql_api_client.get("/api/v1/auth/me", headers=old_headers)).status_code == 401
    me_new = await mysql_api_client.get("/api/v1/auth/me", headers=new_headers)
    assert me_new.status_code == 200
    assert me_new.json()["nickname"] == "国服新昵称✨"

    # Old password login fails; new password login succeeds
    assert (
        await mysql_api_client.post(
            "/api/v1/auth/login",
            json={"username": "p1_user", "password": "OldPass123!"},
        )
    ).status_code == 401
    assert (
        await mysql_api_client.post(
            "/api/v1/auth/login",
            json={"username": "p1_user", "password": "NewPass456!"},
        )
    ).status_code == 200


async def test_p1_2_admin_game_options_crud_protect_referenced_and_audit(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    admin = await _register(mysql_api_client, username="p1_admin", nickname="字典管理员")
    normal = await _register(mysql_api_client, username="p1_normal", nickname="普通玩家")
    await db_session.execute(
        update(User).where(User.id == admin["user"]["id"]).values(role=UserRole.ADMIN.value)
    )
    await db_session.commit()

    a_hdr = {"Authorization": f"Bearer {admin['access_token']}"}
    u_hdr = {"Authorization": f"Bearer {normal['access_token']}"}

    # Regular user blocked from admin games CRUD
    assert (await mysql_api_client.get("/api/v1/admin/games", headers=u_hdr)).status_code == 403
    assert (
        await mysql_api_client.post(
            "/api/v1/admin/games",
            headers=u_hdr,
            json={"game_name": "测试", "server_name": "一区"},
        )
    ).status_code == 403

    # Create two options & block duplicate
    g1 = (
        await mysql_api_client.post(
            "/api/v1/admin/games",
            headers=a_hdr,
            json={"game_name": "CS2", "server_name": "完美平台", "sort_order": 5},
        )
    ).json()
    g2 = (
        await mysql_api_client.post(
            "/api/v1/admin/games",
            headers=a_hdr,
            json={"game_name": "CS2", "server_name": "官匹国服", "sort_order": 15},
        )
    ).json()

    dup = await mysql_api_client.post(
        "/api/v1/admin/games",
        headers=a_hdr,
        json={"game_name": "CS2", "server_name": "完美平台", "sort_order": 5},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == ErrorCode.DUPLICATE_RESOURCE.value

    # Publish a task referencing g1 so g1 becomes protected from physical deletion
    create_t = await mysql_api_client.post(
        "/api/v1/tasks",
        headers=u_hdr,
        json={
            "game_option_id": g1["id"],
            "title": "CS2 完美平台冲 S 段位",
            "description": "绿色纯手打，要求枪刚沟通顺畅，时间灵活。",
            "reward_note": "300元",
            "poster_contact": "wx_cs2_p1",
            "accepted_disclaimer": True,
        },
    )
    assert create_t.status_code == 201

    # Referenced option g1 CANNOT be deleted (409), MUST be deactivated instead
    del_used = await mysql_api_client.delete(f"/api/v1/admin/games/{g1['id']}", headers=a_hdr)
    assert del_used.status_code == 409

    # Deactivate g1 -> disappears from public GET /games, still visible in GET /admin/games
    upd = await mysql_api_client.patch(
        f"/api/v1/admin/games/{g1['id']}",
        headers=a_hdr,
        json={"is_active": False, "sort_order": 99},
    )
    assert upd.status_code == 200
    assert upd.json()["is_active"] is False
    assert upd.json()["task_count"] == 1

    pub_games = (await mysql_api_client.get("/api/v1/games")).json()
    assert [g["id"] for g in pub_games] == [g2["id"]]

    admin_games = (await mysql_api_client.get("/api/v1/admin/games", headers=a_hdr)).json()
    assert len(admin_games) == 2

    # Unused option g2 CAN be deleted cleanly
    del_ok = await mysql_api_client.delete(f"/api/v1/admin/games/{g2['id']}", headers=a_hdr)
    assert del_ok.status_code == 200

    # Verify audit trail recorded CREATE / UPDATE / DELETE
    logs = (await mysql_api_client.get("/api/v1/admin/audit-logs", headers=a_hdr)).json()
    actions = {item["action"] for item in logs["items"]}
    assert {"GAME_OPTION_CREATED", "GAME_OPTION_UPDATED", "GAME_OPTION_DELETED"}.issubset(actions)
