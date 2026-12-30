import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import httpx
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import Settings, get_settings
from app.core.enums import ErrorCode, UserRole
from app.core.errors import AppError

_password_hasher = PasswordHasher()
_CONTACT_ENC_PREFIX = "enc:v1:"


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _build_contact_cipher(settings: Settings | None = None) -> MultiFernet:
    cfg = settings or get_settings()
    raw_keys = [k.strip() for k in cfg.CONTACT_ENCRYPTION_KEY.split(",") if k.strip()]
    if raw_keys:
        try:
            fernets = [Fernet(k.encode("ascii")) for k in raw_keys]
        except Exception as exc:
            raise RuntimeError("CONTACT_ENCRYPTION_KEY contains an invalid Fernet key") from exc
        return MultiFernet(fernets)

    if cfg.is_production:
        raise RuntimeError("CONTACT_ENCRYPTION_KEY must be configured in production")

    # Deterministic dev/test fallback derived from SECRET_KEY
    digest = hashlib.sha256(f"contact-enc:{cfg.SECRET_KEY}".encode()).digest()
    derived_key = base64.urlsafe_b64encode(digest)
    return MultiFernet([Fernet(derived_key)])


def encrypt_contact(plain_contact: str, settings: Settings | None = None) -> str:
    """Encrypt PII contact string at rest with versioned prefix."""
    if plain_contact.startswith(_CONTACT_ENC_PREFIX):
        return plain_contact
    cipher = _build_contact_cipher(settings)
    token = cipher.encrypt(plain_contact.encode("utf-8")).decode("ascii")
    return f"{_CONTACT_ENC_PREFIX}{token}"


def decrypt_contact(stored_contact: str, settings: Settings | None = None) -> str:
    """Decrypt stored contact string (gracefully passes through legacy plaintext rows)."""
    if not stored_contact.startswith(_CONTACT_ENC_PREFIX):
        return stored_contact
    cipher = _build_contact_cipher(settings)
    raw_token = stored_contact[len(_CONTACT_ENC_PREFIX) :].encode("ascii")
    try:
        return cipher.decrypt(raw_token).decode("utf-8")
    except InvalidToken as exc:
        raise AppError(
            code=ErrorCode.INTERNAL_SERVER_ERROR,
            message="联系方式解密失败，请联系管理员检查加密密钥配置",
            status_code=500,
        ) from exc


def create_access_token(
    *,
    user_id: int,
    token_version: int,
    role: UserRole | str,
    settings: Settings | None = None,
) -> str:
    cfg = settings or get_settings()
    role_str = role.value if isinstance(role, UserRole) else str(role)
    expire_minutes = (
        cfg.ADMIN_TOKEN_EXPIRE_MINUTES
        if role_str == UserRole.ADMIN.value
        else cfg.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=expire_minutes)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "role": role_str,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, cfg.SECRET_KEY, algorithm=cfg.JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, object]:
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            cfg.SECRET_KEY,
            algorithms=[cfg.JWT_ALGORITHM],
            options={"require": ["sub", "ver", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="登录状态无效或已过期，请重新登录",
            status_code=401,
        ) from exc
    return payload


def verify_invite_code(provided: str | None, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    if not cfg.INVITE_CODE_REQUIRED:
        return
    if not provided or not hmac.compare_digest(provided.strip(), cfg.DEFAULT_INVITE_CODE):
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="邀请码无效，请联系内测管理员获取有效邀请码",
            status_code=403,
        )


async def verify_turnstile_token(
    token: str | None,
    remote_ip: str | None = None,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    if not cfg.TURNSTILE_ENABLED:
        return
    if not token:
        raise AppError(
            code=ErrorCode.VALIDATION_ERROR,
            message="请先完成人机验证",
            status_code=400,
        )
    if not cfg.TURNSTILE_SECRET_KEY:
        raise AppError(
            code=ErrorCode.SERVICE_UNAVAILABLE,
            message="人机验证服务未配置完成",
            status_code=503,
        )

    form_data = {"secret": cfg.TURNSTILE_SECRET_KEY, "response": token}
    if remote_ip:
        form_data["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data=form_data,
            )
            data = resp.json()
    except Exception as exc:
        raise AppError(
            code=ErrorCode.SERVICE_UNAVAILABLE,
            message="人机验证校验超时，请稍后重试",
            status_code=503,
        ) from exc

    if not data.get("success"):
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="人机验证未通过，请刷新重试",
            status_code=403,
        )
