"""Security hardening regression suite (S-1 ~ S-6):
- S-1: Anti-XFF spoofing, bounded OOM-safe rate limiter, per-username login & search limits
- S-2: Registration nickname filter, NFKC/separator/CN-digit/euphemism blocking, anti-cheat allow
- S-3: Fernet contact encryption at rest, MultiFernet rotation & prod missing-key guardrail
- S-4: Shorter ADMIN JWT TTL, prod /meta/contracts 404 & /readyz detail suppression
- S-5: Anti-contact-harvesting circuit breaker + audit trail
- S-6: 64KB body cap (413), deep pagination cap (422), prod script guardrails
"""

from unittest.mock import AsyncMock, patch

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.content_filter import validate_public_text_field
from app.core.enums import ErrorCode, UserRole
from app.core.errors import AppError
from app.core.rate_limit import (
    InMemorySlidingWindowLimiter,
    extract_client_ip,
    reset_rate_limiter,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_contact,
    encrypt_contact,
)
from app.main import create_app
from app.models import AuditLog, GameOption, Task, TaskApplication, User
from scripts.create_admin import create_admin
from scripts.seed_demo_tasks import seed_demo_tasks

_TEST_FERNET_KEY = Fernet.generate_key().decode("ascii")


# ---------------------------------------------------------------------------
# S-1: Anti-XFF Spoofing, Bounded Limiter (OOM Guard), Per-Username & Search RL
# ---------------------------------------------------------------------------


def test_s1_bounded_limiter_evicts_and_never_grows_unbounded() -> None:
    limiter = InMemorySlidingWindowLimiter()
    for i in range(150):
        limiter.check_and_record(f"flood:{i}", limit=5, window_seconds=60, max_buckets=50)
    assert limiter.bucket_count <= 50


def test_s1_extract_client_ip_blocks_xff_spoofing_and_uses_rightmost_trusted_hop() -> None:
    class _Client:
        host = "198.51.100.10"

    class _Req:
        def __init__(self, xff: str) -> None:
            self.headers = {"X-Forwarded-For": xff} if xff else {}
            self.client = _Client()

    # TRUSTED_PROXY_COUNT=0 -> ignore spoofed XFF completely
    with patch(
        "app.core.rate_limit.get_settings",
        return_value=Settings(TRUSTED_PROXY_COUNT=0),
    ):
        assert extract_client_ip(_Req("1.2.3.4, 5.6.7.8")) == "198.51.100.10"  # type: ignore[arg-type]

    # TRUSTED_PROXY_COUNT=1 -> pick rightmost IP appended by trusted proxy, ignore attacker prefix
    with patch(
        "app.core.rate_limit.get_settings",
        return_value=Settings(TRUSTED_PROXY_COUNT=1),
    ):
        assert extract_client_ip(_Req("9.9.9.9, 203.0.113.42")) == "203.0.113.42"  # type: ignore[arg-type]


async def test_s1_xff_spoofing_cannot_bypass_login_rate_limit_and_search_is_limited(
    mysql_api_client: AsyncClient,
) -> None:
    settings = get_settings()
    reset_rate_limiter()

    # Rotate fake X-Forwarded-For on every request -> still hits per-IP + per-username limit!
    last_resp = None
    for i in range(settings.RATE_LIMIT_LOGIN_USER_PER_MIN + 2):
        last_resp = await mysql_api_client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": f"10.0.{i // 250}.{i % 250 + 1}"},
            json={"username": "victim_account", "password": "WrongPassword!"},
        )
    assert last_resp is not None
    assert last_resp.status_code == 429

    # Keyword LIKE search rate limiting
    reset_rate_limiter()
    search_resp = None
    for _ in range(settings.RATE_LIMIT_SEARCH_PER_MIN + 1):
        search_resp = await mysql_api_client.get("/api/v1/tasks", params={"keyword": "王者"})
    assert search_resp is not None
    assert search_resp.status_code == 429


# ---------------------------------------------------------------------------
# S-2: Contact Filter Normalization & Registration Nickname Protection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "obfuscated",
    [
        "加我１３８１２３４５６７８",
        "联系 138-1234-5678",
        "手机 138 1234 5678",
        "电话一三八一二三四五六七八",
        "绿泡泡 abc_99887",
        "薇心：my_wx_id01",
        "ＶＸ: fullwidth_id",
    ],
)
def test_s2_content_filter_blocks_obfuscated_contacts(obfuscated: str) -> None:
    with pytest.raises(AppError) as exc_info:
        validate_public_text_field("测试文本", obfuscated)
    assert exc_info.value.status_code == 400


def test_s2_content_filter_allows_legit_anticheat_disclaimer() -> None:
    validate_public_text_field("任务描述", "纯手打要求稳定，拒绝任何外挂和科技，严禁开挂。")


async def test_s2_register_blocks_contact_leak_in_nickname(
    mysql_api_client: AsyncClient,
) -> None:
    resp = await mysql_api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "leak_nick_user",
            "nickname": "加微信wx_998877",
            "password": "StrongPassword123!",
            "invite_code": get_settings().DEFAULT_INVITE_CODE,
        },
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == ErrorCode.VALIDATION_ERROR.value


# ---------------------------------------------------------------------------
# S-3: Fernet Contact Encryption at Rest & Key Rotation
# ---------------------------------------------------------------------------


def test_s3_fernet_contact_encryption_and_multifernet_key_rotation() -> None:
    key_old = Fernet.generate_key().decode("ascii")
    key_new = Fernet.generate_key().decode("ascii")

    cfg_old = Settings(CONTACT_ENCRYPTION_KEY=key_old)
    cipher_text = encrypt_contact("wx_secret_user_123", settings=cfg_old)
    assert cipher_text.startswith("enc:v1:")
    assert "wx_secret_user_123" not in cipher_text

    # Rotate key: new key first, old key second -> decrypts old ciphertext cleanly
    cfg_rotated = Settings(CONTACT_ENCRYPTION_KEY=f"{key_new},{key_old}")
    assert decrypt_contact(cipher_text, settings=cfg_rotated) == "wx_secret_user_123"

    # Legacy plaintext row remains readable
    assert decrypt_contact("legacy_plain_wx", settings=cfg_rotated) == "legacy_plain_wx"

    # Production refuses startup without explicit CONTACT_ENCRYPTION_KEY
    with pytest.raises(RuntimeError, match="CONTACT_ENCRYPTION_KEY"):
        create_app(
            Settings(
                APP_ENV="production",
                DEBUG=False,
                SECRET_KEY="prod-super-strong-random-key-for-fernet-guard-test",
                CONTACT_ENCRYPTION_KEY="",
                CORS_ORIGINS=["https://boost.example.com"],
            )
        )


async def test_s3_contacts_encrypted_in_mysql_and_decrypted_only_for_authorized_parties(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game = GameOption(game_name="王者荣耀", server_name="微信区", sort_order=10)
    db_session.add(game)
    await db_session.commit()
    game_id = game.id

    invite = get_settings().DEFAULT_INVITE_CODE
    poster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "enc_poster",
                "nickname": "加密发单人",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    booster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "enc_booster",
                "nickname": "加密打手",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    p_hdr = {"Authorization": f"Bearer {poster['access_token']}"}
    b_hdr = {"Authorization": f"Bearer {booster['access_token']}"}

    task = (
        await mysql_api_client.post(
            "/api/v1/tasks",
            headers=p_hdr,
            json={
                "game_option_id": game_id,
                "title": "联系方式加密落库验证任务",
                "description": "纯手打要求稳定，拒绝任何外挂，每天晚上可打。",
                "reward_note": "100元",
                "poster_contact": "PLAIN_POSTER_SECRET_888",
                "accepted_disclaimer": True,
            },
        )
    ).json()
    tid = task["id"]

    app_data = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{tid}/applications",
            headers=b_hdr,
            json={
                "applicant_contact": "PLAIN_BOOSTER_SECRET_999",
                "pitch_message": "国服打手纯手打",
            },
        )
    ).json()

    # Inspect raw MySQL rows directly: MUST be ciphertext, NEVER plaintext!
    await db_session.rollback()
    raw_task = await db_session.get(Task, tid)
    raw_app = await db_session.get(TaskApplication, app_data["id"])
    assert raw_task is not None and raw_app is not None
    assert raw_task.poster_contact.startswith("enc:v1:")
    assert "PLAIN_POSTER_SECRET_888" not in raw_task.poster_contact
    assert raw_app.applicant_contact.startswith("enc:v1:")
    assert "PLAIN_BOOSTER_SECRET_999" not in raw_app.applicant_contact

    # Owner edit-draft decrypts poster_contact cleanly
    draft = await mysql_api_client.get(f"/api/v1/tasks/{tid}/edit-draft", headers=p_hdr)
    assert draft.status_code == 200
    assert draft.json()["poster_contact"] == "PLAIN_POSTER_SECRET_888"

    # After matching, both parties receive decrypted contacts
    acc = await mysql_api_client.post(
        f"/api/v1/tasks/{tid}/accept", headers=p_hdr, json={"application_id": app_data["id"]}
    )
    assert acc.status_code == 200
    assert acc.json()["matched_contact"] == {
        "poster_contact": "PLAIN_POSTER_SECRET_888",
        "booster_contact": "PLAIN_BOOSTER_SECRET_999",
    }


# ---------------------------------------------------------------------------
# S-4: Admin Shorter JWT TTL & Production Metadata Suppression
# ---------------------------------------------------------------------------


async def test_s4_admin_short_ttl_and_prod_metadata_hidden() -> None:
    cfg = Settings(
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="prod-super-strong-random-key-for-s4-metadata-test",
        CONTACT_ENCRYPTION_KEY=_TEST_FERNET_KEY,
        CORS_ORIGINS=["https://boost.example.com"],
        ACCESS_TOKEN_EXPIRE_MINUTES=10080,
        ADMIN_TOKEN_EXPIRE_MINUTES=240,
    )
    user_tok = decode_access_token(
        create_access_token(user_id=1, token_version=1, role=UserRole.USER, settings=cfg),
        settings=cfg,
    )
    admin_tok = decode_access_token(
        create_access_token(user_id=2, token_version=1, role=UserRole.ADMIN, settings=cfg),
        settings=cfg,
    )
    user_ttl = int(user_tok["exp"]) - int(user_tok["iat"])  # type: ignore[arg-type]
    admin_ttl = int(admin_tok["exp"]) - int(admin_tok["iat"])  # type: ignore[arg-type]
    assert admin_ttl == 240 * 60
    assert user_ttl == 10080 * 60

    prod_app = create_app(cfg)
    transport = ASGITransport(app=prod_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # /meta/contracts hidden in production (404)
        assert (await client.get("/api/v1/meta/contracts")).status_code == 404

        # /readyz hides internal DB exception class name in production
        with patch(
            "app.routers.health.ping_db",
            new=AsyncMock(return_value=(False, "OperationalError")),
        ):
            r = await client.get("/readyz")
        assert r.status_code == 503
        assert r.json()["detail"] is None


# ---------------------------------------------------------------------------
# S-5: Anti-Contact-Harvesting Circuit Breaker
# ---------------------------------------------------------------------------


async def test_s5_contact_harvesting_circuit_breaker_blocks_abusive_poster(
    mysql_api_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    game = GameOption(game_name="无畏契约", server_name="国服", sort_order=10)
    db_session.add(game)
    await db_session.commit()
    game_id = game.id

    invite = get_settings().DEFAULT_INVITE_CODE
    poster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "harvest_poster",
                "nickname": "高频重开发单人",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    booster = (
        await mysql_api_client.post(
            "/api/v1/auth/register",
            json={
                "username": "harvest_booster",
                "nickname": "受害打手",
                "password": "Password123!",
                "invite_code": invite,
            },
        )
    ).json()
    p_hdr = {"Authorization": f"Bearer {poster['access_token']}"}
    b_hdr = {"Authorization": f"Bearer {booster['access_token']}"}

    task = (
        await mysql_api_client.post(
            "/api/v1/tasks",
            headers=p_hdr,
            json={
                "game_option_id": game_id,
                "title": "高薪假单测试防套取联系方式",
                "description": "这是一个用来测试防套取联系方式熔断的任务。",
                "reward_note": "999元",
                "poster_contact": "wx_harvester",
                "accepted_disclaimer": True,
            },
        )
    ).json()
    app_data = (
        await mysql_api_client.post(
            f"/api/v1/tasks/{task['id']}/applications",
            headers=b_hdr,
            json={"applicant_contact": "wx_victim_secret", "pitch_message": "实力接单"},
        )
    ).json()

    # Simulate poster having hit MAX_POSTER_CANCEL_AFTER_MATCH
    await db_session.execute(
        update(User)
        .where(User.id == poster["user"]["id"])
        .values(cancel_after_match_count=get_settings().MAX_POSTER_CANCEL_AFTER_MATCH)
    )
    await db_session.commit()

    blocked = await mysql_api_client.post(
        f"/api/v1/tasks/{task['id']}/accept",
        headers=p_hdr,
        json={"application_id": app_data["id"]},
    )
    assert blocked.status_code == 403
    assert "wx_victim_secret" not in blocked.text

    await db_session.rollback()
    log = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "CONTACT_HARVEST_GUARD_BLOCKED",
            AuditLog.target_id == poster["user"]["id"],
        )
    )
    assert log is not None


# ---------------------------------------------------------------------------
# S-6: Body Size Cap (413), Deep Pagination Cap (422) & Prod Script Guardrails
# ---------------------------------------------------------------------------


async def test_s6_oversized_body_deep_pagination_and_prod_script_guards(
    api_client: AsyncClient,
) -> None:
    huge_payload = "A" * (get_settings().MAX_REQUEST_BODY_BYTES + 1024)
    resp = await api_client.post(
        "/api/v1/auth/login",
        content=huge_payload,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 413

    deep_page = await api_client.get("/api/v1/tasks", params={"page": 201})
    assert deep_page.status_code == 422

    # Demo seeder & default admin password refuse execution in production
    prod_weak_cfg = Settings(
        APP_ENV="production",
        DEBUG=False,
        SEED_ADMIN_PASSWORD="ChangeMe123!",
    )
    with (
        patch("scripts.seed_demo_tasks.get_settings", return_value=prod_weak_cfg),
        pytest.raises(RuntimeError, match="production"),
    ):
        await seed_demo_tasks()

    with (
        patch("scripts.create_admin.get_settings", return_value=prod_weak_cfg),
        pytest.raises(RuntimeError, match="production"),
    ):
        await create_admin()
