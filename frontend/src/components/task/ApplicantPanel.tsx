import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { ApiError } from "../../api/client";
import {
  applyForTask,
  withdrawApplication,
  type TaskDetailCapabilitiesOut,
} from "../../api/matching";
import { ApplicationStatusPill } from "../ApplicationStatusPill";
import { useToast } from "../ToastProvider";

interface ApplicantPanelProps {
  detail: TaskDetailCapabilitiesOut;
}

export function ApplicantPanel({ detail }: ApplicantPanelProps) {
  const { task, viewer_role, allowed_actions, my_application } = detail;
  const location = useLocation();
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const [contact, setContact] = useState("");
  const [pitch, setPitch] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const canApply = allowed_actions.includes("apply");
  const canWithdraw = allowed_actions.includes("withdraw") && my_application?.status === "PENDING";

  const invalidateRelated = () => {
    void queryClient.invalidateQueries({ queryKey: ["task", task.id] });
    void queryClient.invalidateQueries({ queryKey: ["me-applications"] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  };

  const applyMutation = useMutation({
    mutationFn: () =>
      applyForTask(task.id, {
        applicant_contact: contact.trim(),
        pitch_message: pitch.trim(),
      }),
    onSuccess: () => {
      setContact("");
      setPitch("");
      setFormError(null);
      invalidateRelated();
      showToast("接单申请已提交，等待发单人选定", "success");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "提交申请失败";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  const withdrawMutation = useMutation({
    mutationFn: () => withdrawApplication(my_application!.id),
    onSuccess: () => {
      invalidateRelated();
      showToast("已撤回该申请（若任务仍在招募中，你仍可重新申请）", "info");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "撤回申请失败";
      showToast(msg, "error");
    },
  });

  if (viewer_role === "GUEST") {
    return (
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6 text-center">
        <h2 className="text-base font-semibold text-white">想接这个代打任务？</h2>
        <p className="mt-1.5 text-sm text-slate-400">
          登录后即可提交接单申请，发单人选定你后系统将自动解锁双方联系方式。
        </p>
        <Link
          to={`/auth?redirect=${encodeURIComponent(location.pathname)}`}
          className="mt-4 inline-block rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500"
        >
          立即登录 / 注册
        </Link>
      </section>
    );
  }

  if (viewer_role === "POSTER" || viewer_role === "MATCHED_BOOSTER" || viewer_role === "ADMIN") {
    return null;
  }

  const handleApplySubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (contact.trim().length < 3) {
      setFormError("请填写有效的联系方式（至少 3 个字符）");
      return;
    }
    if (pitch.trim().length < 4) {
      setFormError("请简单介绍你的段位实力或可打时间（至少 4 个字符）");
      return;
    }
    applyMutation.mutate();
  };

  return (
    <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-white">打手接单申请</h2>
        {my_application && (
          <ApplicationStatusPill
            status={my_application.status}
            closeReason={my_application.close_reason}
          />
        )}
      </div>

      {my_application && my_application.status === "PENDING" && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4">
          <p className="text-sm font-medium text-amber-200">你已提交申请，正在等待发单人选定</p>
          <p className="mt-2 rounded-lg bg-slate-950/60 p-3 text-xs leading-relaxed text-slate-300">
            我的自荐：{my_application.pitch_message}
          </p>
          {canWithdraw && (
            <div className="mt-3 flex justify-end">
              <button
                type="button"
                disabled={withdrawMutation.isPending}
                onClick={() => withdrawMutation.mutate()}
                className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
              >
                {withdrawMutation.isPending ? "撤回中…" : "撤回申请"}
              </button>
            </div>
          )}
        </div>
      )}

      {my_application &&
        (my_application.status === "WITHDRAWN" || my_application.status === "REJECTED") && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs text-slate-400">
            你上一次对该任务的申请状态为「
            {my_application.status === "WITHDRAWN" ? "已撤回" : "未中选/已关闭"}
            」。{canApply ? "当前任务仍开放招募，你可以重新提交新申请：" : "当前任务已停止招募。"}
          </div>
        )}

      {canApply ? (
        <form onSubmit={handleApplySubmit} className="space-y-4">
          {formError && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200">
              {formError}
            </div>
          )}

          <div>
            <label
              htmlFor="apply-pitch"
              className="mb-1.5 block text-sm font-medium text-slate-200"
            >
              接单自荐说明（禁止在自荐中填写微信号/QQ/手机号）
            </label>
            <textarea
              id="apply-pitch"
              rows={3}
              maxLength={500}
              value={pitch}
              onChange={(e) => setPitch(e.target.value)}
              placeholder="例如：国服在榜打野，历史 2400 分，今晚 20:00 起可连打，预计 2 天完成。"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <div>
            <label
              htmlFor="apply-contact"
              className="mb-1.5 block text-sm font-medium text-indigo-200"
            >
              你的私密联系方式（脱敏保存，仅中选后对发单人可见）
            </label>
            <input
              id="apply-contact"
              type="text"
              maxLength={120}
              value={contact}
              onChange={(e) => setContact(e.target.value)}
              placeholder="例如：微信 xxx 或 QQ xxx"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <button
            type="submit"
            disabled={applyMutation.isPending}
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50 sm:w-auto sm:px-6"
          >
            {applyMutation.isPending ? "提交中…" : "提交接单申请"}
          </button>
        </form>
      ) : (
        !my_application && (
          <p className="text-sm text-slate-400">该任务当前不在招募中，暂不接受新的接单申请。</p>
        )
      )}
    </section>
  );
}
