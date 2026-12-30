import { apiRequest } from "./client";
import type { components } from "./schema";

export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type AuthTokenOut = components["schemas"]["AuthTokenOut"];
export type UserMeOut = components["schemas"]["UserMeOut"];
export type PublicConfigOut = components["schemas"]["PublicConfigOut"];
export type UpdateNicknameRequest = components["schemas"]["UpdateNicknameRequest"];
export type ChangePasswordRequest = components["schemas"]["ChangePasswordRequest"];

export function fetchPublicConfig(): Promise<PublicConfigOut> {
  return apiRequest<PublicConfigOut>("/api/v1/meta/public-config");
}

export function registerUser(payload: RegisterRequest): Promise<AuthTokenOut> {
  return apiRequest<AuthTokenOut>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginRequest): Promise<AuthTokenOut> {
  return apiRequest<AuthTokenOut>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchCurrentUser(): Promise<UserMeOut> {
  return apiRequest<UserMeOut>("/api/v1/auth/me");
}

export function updateMyNickname(payload: UpdateNicknameRequest): Promise<UserMeOut> {
  return apiRequest<UserMeOut>("/api/v1/auth/me/nickname", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function changeMyPassword(payload: ChangePasswordRequest): Promise<AuthTokenOut> {
  return apiRequest<AuthTokenOut>("/api/v1/auth/me/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
