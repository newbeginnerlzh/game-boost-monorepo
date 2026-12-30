import { apiRequest } from "./client";
import type { components } from "./schema";

export type ReportHandleStatus = components["schemas"]["ReportHandleStatus"];
export type AdminReportListOut = components["schemas"]["AdminReportListOut"];
export type AdminUserListOut = components["schemas"]["AdminUserListOut"];
export type AdminActionResultOut = components["schemas"]["AdminActionResultOut"];
export type AuditLogListOut = components["schemas"]["AuditLogListOut"];
export type AdminGameOptionOut = components["schemas"]["AdminGameOptionOut"];
export type AdminGameCreateRequest = components["schemas"]["AdminGameCreateRequest"];
export type AdminGameUpdateRequest = components["schemas"]["AdminGameUpdateRequest"];

export function fetchAdminReports(params: {
  handle_status?: ReportHandleStatus;
  page?: number;
  page_size?: number;
} = {}): Promise<AdminReportListOut> {
  const qs = new URLSearchParams();
  if (params.handle_status) qs.set("handle_status", params.handle_status);
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const q = qs.toString();
  return apiRequest<AdminReportListOut>(`/api/v1/admin/reports${q ? `?${q}` : ""}`);
}

export function adminDismissReport(reportId: number, note = ""): Promise<AdminActionResultOut> {
  return apiRequest<AdminActionResultOut>(`/api/v1/admin/reports/${reportId}/dismiss`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function adminForceRemoveTask(taskId: number, note = ""): Promise<AdminActionResultOut> {
  return apiRequest<AdminActionResultOut>(`/api/v1/admin/tasks/${taskId}/remove`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function fetchAdminUsers(params: {
  keyword?: string;
  is_banned?: boolean;
  page?: number;
  page_size?: number;
} = {}): Promise<AdminUserListOut> {
  const qs = new URLSearchParams();
  if (params.keyword?.trim()) qs.set("keyword", params.keyword.trim());
  if (params.is_banned !== undefined) qs.set("is_banned", String(params.is_banned));
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const q = qs.toString();
  return apiRequest<AdminUserListOut>(`/api/v1/admin/users${q ? `?${q}` : ""}`);
}

export function adminBanUser(userId: number, note = ""): Promise<AdminActionResultOut> {
  return apiRequest<AdminActionResultOut>(`/api/v1/admin/users/${userId}/ban`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function adminUnbanUser(userId: number, note = ""): Promise<AdminActionResultOut> {
  return apiRequest<AdminActionResultOut>(`/api/v1/admin/users/${userId}/unban`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function fetchAdminAuditLogs(params: {
  target_type?: string;
  action?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<AuditLogListOut> {
  const qs = new URLSearchParams();
  if (params.target_type) qs.set("target_type", params.target_type);
  if (params.action) qs.set("action", params.action);
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const q = qs.toString();
  return apiRequest<AuditLogListOut>(`/api/v1/admin/audit-logs${q ? `?${q}` : ""}`);
}

export function fetchAdminGames(): Promise<AdminGameOptionOut[]> {
  return apiRequest<AdminGameOptionOut[]>("/api/v1/admin/games");
}

export function adminCreateGameOption(
  payload: AdminGameCreateRequest
): Promise<AdminGameOptionOut> {
  return apiRequest<AdminGameOptionOut>("/api/v1/admin/games", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function adminUpdateGameOption(
  gameOptionId: number,
  payload: AdminGameUpdateRequest
): Promise<AdminGameOptionOut> {
  return apiRequest<AdminGameOptionOut>(`/api/v1/admin/games/${gameOptionId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function adminDeleteGameOption(gameOptionId: number): Promise<AdminActionResultOut> {
  return apiRequest<AdminActionResultOut>(`/api/v1/admin/games/${gameOptionId}`, {
    method: "DELETE",
  });
}
