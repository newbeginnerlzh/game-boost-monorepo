import { apiRequest } from "./client";
import type { components } from "./schema";

export type ApplyTaskRequest = components["schemas"]["ApplyTaskRequest"];
export type ApplicationSelfOut = components["schemas"]["ApplicationSelfOut"];
export type ApplicationStatus = components["schemas"]["ApplicationStatus"];
export type ApplicationCloseReason = components["schemas"]["ApplicationCloseReason"];
export type PosterApplicationItemOut = components["schemas"]["PosterApplicationItemOut"];
export type TaskDetailCapabilitiesOut = components["schemas"]["TaskDetailCapabilitiesOut"];
export type MatchedContactOut = components["schemas"]["MatchedContactOut"];
export type MyTaskListOut = components["schemas"]["MyTaskListOut"];
export type MyApplicationListOut = components["schemas"]["MyApplicationListOut"];
export type TaskStatus = components["schemas"]["TaskStatus"];

export function applyForTask(
  taskId: number,
  payload: ApplyTaskRequest
): Promise<ApplicationSelfOut> {
  return apiRequest<ApplicationSelfOut>(`/api/v1/tasks/${taskId}/applications`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function withdrawApplication(applicationId: number): Promise<ApplicationSelfOut> {
  return apiRequest<ApplicationSelfOut>(`/api/v1/applications/${applicationId}/withdraw`, {
    method: "POST",
  });
}

export function fetchTaskApplications(taskId: number): Promise<PosterApplicationItemOut[]> {
  return apiRequest<PosterApplicationItemOut[]>(`/api/v1/tasks/${taskId}/applications`);
}

export function acceptTaskApplication(
  taskId: number,
  applicationId: number
): Promise<TaskDetailCapabilitiesOut> {
  return apiRequest<TaskDetailCapabilitiesOut>(`/api/v1/tasks/${taskId}/accept`, {
    method: "POST",
    body: JSON.stringify({ application_id: applicationId }),
  });
}

export function completeTask(taskId: number): Promise<TaskDetailCapabilitiesOut> {
  return apiRequest<TaskDetailCapabilitiesOut>(`/api/v1/tasks/${taskId}/complete`, {
    method: "POST",
  });
}

export function reopenTask(taskId: number): Promise<TaskDetailCapabilitiesOut> {
  return apiRequest<TaskDetailCapabilitiesOut>(`/api/v1/tasks/${taskId}/reopen`, {
    method: "POST",
  });
}

export function cancelTask(taskId: number): Promise<TaskDetailCapabilitiesOut> {
  return apiRequest<TaskDetailCapabilitiesOut>(`/api/v1/tasks/${taskId}/cancel`, {
    method: "POST",
  });
}

export function fetchMyTasks(params: {
  status?: TaskStatus;
  page?: number;
  page_size?: number;
} = {}): Promise<MyTaskListOut> {
  const qs = new URLSearchParams();
  if (params.status) qs.set("status", params.status);
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const q = qs.toString();
  return apiRequest<MyTaskListOut>(`/api/v1/me/tasks${q ? `?${q}` : ""}`);
}

export function fetchMyApplications(params: {
  status?: ApplicationStatus;
  page?: number;
  page_size?: number;
} = {}): Promise<MyApplicationListOut> {
  const qs = new URLSearchParams();
  if (params.status) qs.set("status", params.status);
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const q = qs.toString();
  return apiRequest<MyApplicationListOut>(`/api/v1/me/applications${q ? `?${q}` : ""}`);
}
