import { apiRequest } from "./client";
import type { components } from "./schema";

export type GameOptionOut = components["schemas"]["GameOptionOut"];
export type TaskPublicOut = components["schemas"]["TaskPublicOut"];
export type TaskStatus = components["schemas"]["TaskStatus"];
export type TaskListOut = components["schemas"]["TaskListOut"];
export type TaskCreateRequest = components["schemas"]["TaskCreateRequest"];
export type TaskUpdateRequest = components["schemas"]["TaskUpdateRequest"];
export type TaskEditDraftOut = components["schemas"]["TaskEditDraftOut"];
export type TaskDetailCapabilitiesOut = components["schemas"]["TaskDetailCapabilitiesOut"];

export interface ListTasksParams {
  game_name?: string;
  game_option_id?: number;
  status?: TaskStatus;
  keyword?: string;
  page?: number;
  page_size?: number;
}

export function fetchGameOptions(): Promise<GameOptionOut[]> {
  return apiRequest<GameOptionOut[]>("/api/v1/games");
}

export function fetchTasks(params: ListTasksParams = {}): Promise<TaskListOut> {
  const qs = new URLSearchParams();
  if (params.game_name) qs.set("game_name", params.game_name);
  if (params.game_option_id) qs.set("game_option_id", String(params.game_option_id));
  if (params.status) qs.set("status", params.status);
  if (params.keyword?.trim()) qs.set("keyword", params.keyword.trim());
  if (params.page) qs.set("page", String(params.page));
  if (params.page_size) qs.set("page_size", String(params.page_size));
  const query = qs.toString();
  return apiRequest<TaskListOut>(`/api/v1/tasks${query ? `?${query}` : ""}`);
}

export function fetchTaskDetail(taskId: number): Promise<TaskDetailCapabilitiesOut> {
  return apiRequest<TaskDetailCapabilitiesOut>(`/api/v1/tasks/${taskId}`);
}

export function fetchTaskEditDraft(taskId: number): Promise<TaskEditDraftOut> {
  return apiRequest<TaskEditDraftOut>(`/api/v1/tasks/${taskId}/edit-draft`);
}

export function createTask(payload: TaskCreateRequest): Promise<TaskPublicOut> {
  return apiRequest<TaskPublicOut>("/api/v1/tasks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTask(taskId: number, payload: TaskUpdateRequest): Promise<TaskPublicOut> {
  return apiRequest<TaskPublicOut>(`/api/v1/tasks/${taskId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}
