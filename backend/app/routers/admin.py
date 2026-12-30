from typing import Annotated

from fastapi import APIRouter, Body, Query, status

from app.core.deps import AdminUser, DbSession
from app.core.enums import ReportHandleStatus
from app.schemas.moderation import (
    AdminActionNoteRequest,
    AdminActionResultOut,
    AdminGameCreateRequest,
    AdminGameOptionOut,
    AdminGameUpdateRequest,
    AdminReportListOut,
    AdminUserListOut,
    AuditLogListOut,
)
from app.services.moderation_service import (
    admin_ban_user,
    admin_create_game_option,
    admin_delete_game_option,
    admin_dismiss_report,
    admin_force_remove_task,
    admin_unban_user,
    admin_update_game_option,
    list_admin_game_options,
    list_admin_reports,
    list_admin_users,
    list_audit_logs,
)

admin_router = APIRouter(prefix="/admin", tags=["admin"])


@admin_router.get(
    "/reports",
    response_model=AdminReportListOut,
    operation_id="adminListReports",
)
async def admin_reports(
    _admin: AdminUser,
    db: DbSession,
    handle_status: Annotated[ReportHandleStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AdminReportListOut:
    return await list_admin_reports(
        db,
        handle_status=handle_status,
        page=page,
        page_size=page_size,
    )


@admin_router.post(
    "/reports/{report_id}/dismiss",
    response_model=AdminActionResultOut,
    operation_id="adminDismissReport",
)
async def dismiss_report(
    report_id: int,
    admin_user: AdminUser,
    db: DbSession,
    payload: Annotated[AdminActionNoteRequest | None, Body()] = None,
) -> AdminActionResultOut:
    note = payload.note if payload else ""
    return await admin_dismiss_report(db, admin_user, report_id, note=note)


@admin_router.post(
    "/tasks/{task_id}/remove",
    response_model=AdminActionResultOut,
    operation_id="adminForceRemoveTask",
)
async def force_remove_task(
    task_id: int,
    admin_user: AdminUser,
    db: DbSession,
    payload: Annotated[AdminActionNoteRequest | None, Body()] = None,
) -> AdminActionResultOut:
    note = payload.note if payload else ""
    return await admin_force_remove_task(db, admin_user, task_id, note=note)


@admin_router.get(
    "/users",
    response_model=AdminUserListOut,
    operation_id="adminListUsers",
)
async def admin_users(
    _admin: AdminUser,
    db: DbSession,
    keyword: Annotated[str | None, Query(max_length=64)] = None,
    is_banned: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AdminUserListOut:
    return await list_admin_users(
        db,
        keyword=keyword,
        is_banned=is_banned,
        page=page,
        page_size=page_size,
    )


@admin_router.post(
    "/users/{user_id}/ban",
    response_model=AdminActionResultOut,
    operation_id="adminBanUser",
)
async def ban_user(
    user_id: int,
    admin_user: AdminUser,
    db: DbSession,
    payload: Annotated[AdminActionNoteRequest | None, Body()] = None,
) -> AdminActionResultOut:
    note = payload.note if payload else ""
    return await admin_ban_user(db, admin_user, user_id, note=note)


@admin_router.post(
    "/users/{user_id}/unban",
    response_model=AdminActionResultOut,
    operation_id="adminUnbanUser",
)
async def unban_user(
    user_id: int,
    admin_user: AdminUser,
    db: DbSession,
    payload: Annotated[AdminActionNoteRequest | None, Body()] = None,
) -> AdminActionResultOut:
    note = payload.note if payload else ""
    return await admin_unban_user(db, admin_user, user_id, note=note)


@admin_router.get(
    "/audit-logs",
    response_model=AuditLogListOut,
    operation_id="adminListAuditLogs",
)
async def audit_logs(
    _admin: AdminUser,
    db: DbSession,
    target_type: Annotated[str | None, Query(max_length=32)] = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AuditLogListOut:
    return await list_audit_logs(
        db,
        target_type=target_type,
        action=action,
        page=page,
        page_size=page_size,
    )


@admin_router.get(
    "/games",
    response_model=list[AdminGameOptionOut],
    operation_id="adminListGameOptions",
)
async def admin_games(_admin: AdminUser, db: DbSession) -> list[AdminGameOptionOut]:
    return await list_admin_game_options(db)


@admin_router.post(
    "/games",
    response_model=AdminGameOptionOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="adminCreateGameOption",
)
async def create_game_option(
    payload: AdminGameCreateRequest,
    admin_user: AdminUser,
    db: DbSession,
) -> AdminGameOptionOut:
    return await admin_create_game_option(db, admin_user, payload)


@admin_router.patch(
    "/games/{game_option_id}",
    response_model=AdminGameOptionOut,
    operation_id="adminUpdateGameOption",
)
async def update_game_option(
    game_option_id: int,
    payload: AdminGameUpdateRequest,
    admin_user: AdminUser,
    db: DbSession,
) -> AdminGameOptionOut:
    return await admin_update_game_option(db, admin_user, game_option_id, payload)


@admin_router.delete(
    "/games/{game_option_id}",
    response_model=AdminActionResultOut,
    operation_id="adminDeleteGameOption",
)
async def delete_game_option(
    game_option_id: int,
    admin_user: AdminUser,
    db: DbSession,
) -> AdminActionResultOut:
    return await admin_delete_game_option(db, admin_user, game_option_id)
