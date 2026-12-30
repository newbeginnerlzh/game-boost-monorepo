import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { fetchPublicConfig, loginUser, registerUser } from "../api/auth";
import { ApiError } from "../api/client";
import { useToast } from "../components/ToastProvider";
import { useAuth } from "../context/AuthContext";

type AuthMode = "login" | "register";

function sanitizeRedirectPath(raw: string | null): string {
  if (!raw) return "/";
  const trimmed = raw.trim();
  // Allow only same-origin relative paths starting with a single "/" (block "//evil.com", "https://...", "\\")
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.includes("\\") ||
    /[\r\n\t]/.test(trimmed)
  ) {
    return "/";
  }
  const pathPart = trimmed.split("?")[0] ?? "";
  if (pathPart.includes("://")) {
    return "/";
  }
  return trimmed;
}

export function AuthPage() {
  const { isAuthenticated, applyAuthSession } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectTarget = sanitizeRedirectPath(searchParams.get("redirect"));

  const [mode, setMode] = useState<AuthMode>(
    searchParams.get("mode") === "register" ? "register" : "login"
  );
  const [username, setUsername] = useState("");
  const [nickname, setNickname] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const configQuery = useQuery({
    queryKey: ["public-config"],
    queryFn: fetchPublicConfig,
    staleTime: 60_000,
  });

  const loginMutation = useMutation({
    mutationFn: loginUser,
    onSuccess: (session) => {
      applyAuthSession(session);
      showToast(`欢迎回来，${session.user.nickname}`, "success");
      navigate(redirectTarget, { replace: true });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "登录失败，请稍后重试";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  const registerMutation = useMutation({
    mutationFn: registerUser,
    onSuccess: (session) => {
      applyAuthSession(session);
      showToast(`注册成功，欢迎加入，${session.user.nickname}`, "success");
      navigate(redirectTarget, { replace: true });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "注册失败，请检查输入信息";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  if (isAuthenticated) {
    return <Navigate to={redirectTarget} replace />;
  }

  const isSubmitting = loginMutation.isPending || registerMutation.isPending;
  const inviteRequired = configQuery.data?.invite_code_required ?? true;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (mode === "login") {
      if (!username.trim() || !password) {
        setFormError("请填写用户名和密码");
        return;
      }
      loginMutation.mutate({ username: username.trim(), password });
      return;
    }

    if (!/^[A-Za-z0-9_]{3,32}$/.test(username.trim())) {
      setFormError("用户名需为 3~32 位字母、数字或下划线");
      return;
    }
    if (nickname.trim().length < 2 || nickname.trim().length > 32) {
      setFormError("展示昵称需为 2~32 个字符");
      return;
    }
    if (password.length < 8) {
      setFormError("登录密码至少需要 8 位字符");
      return;
    }
    if (inviteRequired && !inviteCode.trim()) {
      setFormError("当前内测阶段需要填写有效邀请码");
      return;
    }

    registerMutation.mutate({
      username: username.trim(),
      nickname: nickname.trim(),
      password,
      invite_code: inviteCode.trim() || null,
    });
  };

  return (
    <div className="mx-auto max-w-md py-6 sm:py-10">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 shadow-xl sm:p-8">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-bold text-white">
            {mode === "login" ? "账号登录" : "注册新账号"}
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            纯免费游戏代打信息撮合 · 仅匹配后展示联系方式
          </p>
        </div>

        <div className="mb-6 grid grid-cols-2 rounded-xl border border-slate-800 bg-slate-950 p-1">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setFormError(null);
            }}
            className={`rounded-lg py-2 text-sm font-medium transition ${
              mode === "login"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            登录
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setFormError(null);
            }}
            className={`rounded-lg py-2 text-sm font-medium transition ${
              mode === "register"
                ? "bg-indigo-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            注册
          </button>
        </div>

        {formError && (
          <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="auth-username" className="mb-1.5 block text-sm font-medium text-slate-200">
              用户名
            </label>
            <input
              id="auth-username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="3-32位字母、数字或下划线"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          {mode === "register" && (
            <div>
              <label
                htmlFor="auth-nickname"
                className="mb-1.5 block text-sm font-medium text-slate-200"
              >
                站内昵称
              </label>
              <input
                id="auth-nickname"
                type="text"
                value={nickname}
                onChange={(e) => setNickname(e.target.value)}
                placeholder="例如：国服打野小王（支持 Emoji）"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                required
              />
            </div>
          )}

          <div>
            <label htmlFor="auth-password" className="mb-1.5 block text-sm font-medium text-slate-200">
              密码
            </label>
            <input
              id="auth-password"
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "login" ? "请输入登录密码" : "至少 8 位字符"}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          {mode === "register" && inviteRequired && (
            <div>
              <label
                htmlFor="auth-invite"
                className="mb-1.5 block text-sm font-medium text-slate-200"
              >
                内测邀请码
              </label>
              <input
                id="auth-invite"
                type="text"
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                placeholder="请输入内测邀请码（默认见 .env 配置）"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
                required
              />
              <p className="mt-1 text-xs text-slate-500">
                V1.1 试跑阶段默认开启邀请码防刷机制，可在后端 .env 中调整。
              </p>
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="mt-2 w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? "提交中…" : mode === "login" ? "立即登录" : "创建账号"}
          </button>
        </form>
      </div>
    </div>
  );
}
