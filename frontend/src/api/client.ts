export interface ApiErrorPayload {
  code: string;
  message: string;
  request_id?: string;
  details?: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = "ApiError";
    this.status = status;
    this.code = payload.code;
    this.requestId = payload.request_id;
    this.details = payload.details;
  }
}

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

const REQUEST_TIMEOUT_MS = 65_000;
const SLOW_REQUEST_THRESHOLD_MS = 2_500;
const ACCESS_TOKEN_KEY = "gb_access_token";

type SlowListener = (slowCount: number) => void;
type UnauthorizedListener = (reason: { code: string; message: string }) => void;
const slowListeners = new Set<SlowListener>();
let activeSlowRequests = 0;
let unauthorizedHandler: UnauthorizedListener | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedListener | null): void {
  unauthorizedHandler = handler;
}

function notifySlowListeners() {
  for (const listener of slowListeners) {
    listener(activeSlowRequests);
  }
}

export function subscribeSlowRequests(listener: SlowListener): () => void {
  slowListeners.add(listener);
  listener(activeSlowRequests);
  return () => {
    slowListeners.delete(listener);
  };
}

export function getAccessToken(): string | null {
  return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function setAccessToken(token: string | null): void {
  if (token) {
    window.localStorage.setItem(ACCESS_TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let markedSlow = false;
  const slowTimerId = window.setTimeout(() => {
    markedSlow = true;
    activeSlowRequests += 1;
    notifySlowListeners();
  }, SLOW_REQUEST_THRESHOLD_MS);

  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });

    const contentType = response.headers.get("content-type") ?? "";
    const isJson = contentType.includes("application/json");
    const parsed: unknown = isJson ? await response.json() : await response.text();

    if (!response.ok) {
      const apiPayload: ApiErrorPayload =
        isJson && parsed && typeof parsed === "object" && "code" in parsed
          ? (parsed as ApiErrorPayload)
          : {
              code: "HTTP_ERROR",
              message:
                typeof parsed === "string" && parsed ? parsed : `请求失败 (${response.status})`,
              request_id: response.headers.get("X-Request-ID") ?? undefined,
            };

      const isAuthCredentialSubmit =
        path === "/api/v1/auth/login" || path === "/api/v1/auth/me/change-password";
      const isRevoked =
        (!isAuthCredentialSubmit && response.status === 401) ||
        (response.status === 403 && apiPayload.code === "ACCOUNT_BANNED");
      if (isRevoked && token) {
        setAccessToken(null);
        unauthorizedHandler?.({ code: apiPayload.code, message: apiPayload.message });
      }

      throw new ApiError(response.status, apiPayload);
    }

    return parsed as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(408, {
        code: "REQUEST_TIMEOUT",
        message: "服务器响应超时（免费实例可能正在冷启动，请稍后重试）",
      });
    }
    throw new ApiError(0, {
      code: "NETWORK_ERROR",
      message: "无法连接到后端服务，请检查网络或后端是否已启动",
    });
  } finally {
    window.clearTimeout(timeoutId);
    window.clearTimeout(slowTimerId);
    if (markedSlow) {
      activeSlowRequests = Math.max(0, activeSlowRequests - 1);
      notifySlowListeners();
    }
  }
}
