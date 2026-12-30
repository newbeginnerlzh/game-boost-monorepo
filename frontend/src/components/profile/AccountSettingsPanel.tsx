import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { changeMyPassword, updateMyNickname, type UserMeOut } from "../../api/auth";
import { ApiError } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../ToastProvider";

export function AccountSettingsPanel({ user }: { user: UserMeOut }) {
  const queryClient = useQueryClient();
  const { applyAuthSession } = useAuth();
  const { showToast } = useToast();

  const [nickname, setNickname] = useState(user.nickname);
  const [nickError, setNickError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);

  const nickMutation = useMutation({
    mutationFn: () => updateMyNickname({ nickname: nickname.trim() }),
    onSuccess: (updatedUser) => {
      setNickError(null);
      queryClient.setQueryData(["auth", "me"], updatedUser);
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["user-profile", updatedUser.id] });
      showToast("站内昵称已更新", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "修改昵称失败";
      setNickError(msg);
      showToast(msg, "error");
    },
  });

  const pwMutation = useMutation({
    mutationFn: () =>
      changeMyPassword({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    onSuccess: (freshSession) => {
      setPwError(null);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      applyAuthSession(freshSession);
      showToast("密码已修改，其他设备上的旧登录态已立即失效", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "修改密码失败";
      setPwError(msg);
      showToast(msg, "error");
    },
  });

  const handleNicknameSubmit = (e: FormEvent) => {
    e.preventDefault();
    setNickError(null);
    const trimmed = nickname.trim();
    if (trimmed.length < 2 || trimmed.length > 32) {
      setNickError("展示昵称需为 2~32 个字符");
      return;
    }
    if (trimmed === user.nickname) {
      setNickError("新昵称与当前昵称一致");
      return;
    }
    nickMutation.mutate();
  };

  const handlePasswordSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPwError(null);
    if (!currentPassword) {
      setPwError("请输入当前登录密码");
      return;
    }
    if (newPassword.length < 8) {
      setPwError("新密码长度至少需要 8 位字符");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwError("两次输入的新密码不一致");
      return;
    }
    if (newPassword === currentPassword) {
      setPwError("新密码不能与当前密码相同");
      return;
    }
    pwMutation.mutate();
  };

  return (
    <div className="mt-4 grid gap-6 lg:grid-cols-2">
      {/* Nickname Card */}
      <form
        onSubmit={handleNicknameSubmit}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-5"
      >
        <div>
          <h3 className="text-base font-semibold text-white">修改站内昵称</h3>
          <p className="mt-1 text-xs text-slate-400">
            昵称将公开展示在任务大厅、申请列表和信用档案中（禁止夹带联系方式或违规词）。
          </p>
        </div>

        {nickError && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-200">
            {nickError}
          </div>
        )}

        <div>
          <label htmlFor="profile-nickname" className="mb-1.5 block text-xs font-medium text-slate-300">
            新昵称（2~32 字）
          </label>
          <input
            id="profile-nickname"
            type="text"
            maxLength={32}
            value={nickname}
            onChange={(e) => setNickname(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
            required
          />
        </div>

        <button
          type="submit"
          disabled={nickMutation.isPending}
          className="w-full rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50 sm:w-auto"
        >
          {nickMutation.isPending ? "保存中…" : "保存新昵称"}
        </button>
      </form>

      {/* Change Password Card */}
      <form
        onSubmit={handlePasswordSubmit}
        className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-5"
      >
        <div>
          <h3 className="text-base font-semibold text-white">修改登录密码</h3>
          <p className="mt-1 text-xs text-slate-400">
            改密后将递增令牌版本（<code className="text-indigo-300">token_version</code>
            ），当前浏览器会自动续签，其他设备的旧登录态立即失效。
          </p>
        </div>

        {pwError && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-200">
            {pwError}
          </div>
        )}

        <div>
          <label htmlFor="pw-current" className="mb-1.5 block text-xs font-medium text-slate-300">
            当前密码
          </label>
          <input
            id="pw-current"
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
            required
          />
        </div>

        <div>
          <label htmlFor="pw-new" className="mb-1.5 block text-xs font-medium text-slate-300">
            新密码（至少 8 位）
          </label>
          <input
            id="pw-new"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
            required
          />
        </div>

        <div>
          <label htmlFor="pw-confirm" className="mb-1.5 block text-xs font-medium text-slate-300">
            确认新密码
          </label>
          <input
            id="pw-confirm"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2.5 text-base text-white focus:border-indigo-500 focus:outline-none sm:text-sm"
            required
          />
        </div>

        <button
          type="submit"
          disabled={pwMutation.isPending}
          className="w-full rounded-xl bg-amber-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-amber-500 disabled:opacity-50 sm:w-auto"
        >
          {pwMutation.isPending ? "修改中…" : "确认修改密码"}
        </button>
      </form>
    </div>
  );
}
