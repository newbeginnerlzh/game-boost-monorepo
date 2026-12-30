import { apiRequest } from "./client";
import type { components } from "./schema";

export type ReviewRating = components["schemas"]["ReviewRating"];
export type CreateReviewRequest = components["schemas"]["CreateReviewRequest"];
export type ReviewOut = components["schemas"]["ReviewOut"];
export type UserPublicProfileOut = components["schemas"]["UserPublicProfileOut"];
export type CreateReportRequest = components["schemas"]["CreateReportRequest"];
export type ReportSubmitOut = components["schemas"]["ReportSubmitOut"];

export function createTaskReview(
  taskId: number,
  payload: CreateReviewRequest
): Promise<ReviewOut> {
  return apiRequest<ReviewOut>(`/api/v1/tasks/${taskId}/reviews`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchUserPublicProfile(
  userId: number,
  page = 1,
  pageSize = 10
): Promise<UserPublicProfileOut> {
  return apiRequest<UserPublicProfileOut>(
    `/api/v1/users/${userId}/profile?page=${page}&page_size=${pageSize}`
  );
}

export function reportTask(
  taskId: number,
  payload: CreateReportRequest
): Promise<ReportSubmitOut> {
  return apiRequest<ReportSubmitOut>(`/api/v1/tasks/${taskId}/reports`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
