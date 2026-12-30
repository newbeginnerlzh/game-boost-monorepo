import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import {
  cancelTask,
  completeTask,
  reopenTask,
  type TaskDetailCapabilitiesOut,
} from "../../api/matching";
import { useToast } from "../ToastProvider";

type ConfirmKind = "complete" | "reopen" | "cancel" | null;

export function PosterLifecycleBar({ detail }: { detail: TaskDetailCapabilitiesOut }) {
  const { task, allowed_actions } = detail;
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const [confirmKind, setConfirmKind] = useState<ConfirmKind>(null);

  const canEdit = allowed_actions.includes("edit");
  const canComplete = allowed_actions.includes("complete");
  const canReopen = allowed_actions.includes("reopen");
  const canCancel = allowed_actions.includes("cancel");

  const hasAnyAction = canEdit || canComplete || canReopen || canCancel;

  const onActionSuccess = (updated: TaskDetailCapabilitiesOut, msg: string) => {
    setConfirmKind(null);
    queryClient.setQueryData(["task", task.id], updated);
    void queryClient.invalidateQueries({ queryKey: ["task-applications", task.id] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    void queryClient.invalidateQueries({ queryKey: ["me-tasks"] });
    void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    showToast(msg, "success");
  };

  const onActionError = (err: unknown, fallback: string) => {
    setConfirmKind(null);
    const msg = err instanceof ApiError ? err.message : fallback;
    showToast(msg, "error");
  };

  const completeMutation = useMutation({
    mutationFn: () => completeTask(task.id),
    onSuccess: (u) => onActionSuccess(u, "任务已标记完成，双方完成单数已更新！"),
    onError: (e) => onActionError(e, "确认完成失败"),
  });

  const reopenMutation = useMutation({
    mutationFn: () => reopenTask(task.id),
    onSuccess: (u) => onActionSuccess(u, "任务已重新开放招募（已取消原匹配）"),
    onError: (e) => onActionError(e, "重开任务失败"),
  });

  const cancelMutation = useMutation({
    mutationFn: () => cancelTask(task.id),
    onSuccess: (u) => onActionSuccess(u, "任务已取消"),
    onError: (e) => onActionError(e, "取消任务失败"),
  });

  if (!hasAnyAction) {
    return null;
  }

  const isBusy =
    completeMutation.isPending || reopenMutation.isPending || cancelMutation.isPending;

  return (
    <>
      <div className="mt-6 flex flex-wrap items-center justify-end gap-2.5 border-t border-slate-800 pt-5">
        {canEdit && (
          <Link
            to={`/tasks/${task.id}/edit`}
            className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-4 py-2 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/20 sm:text-sm"
          >
            编辑任务
          </Link>
        )}
        {canComplete && (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setConfirmKind("complete")}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-50 sm:text-sm"
          >
            确认代打完成
          </button>
        )}
        {canReopen && (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setConfirmKind("reopen")}
            className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50 sm:text-sm"
          >
            重开招募（已用 {task.reopen_count}/2）
          </button>
        )}
        {canCancel && (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => setConfirmKind("cancel")}
            className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50 sm:text-sm"
          >
            取消任务
          </button>
        )}
      </div>

      {confirmKind && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-white">
              {confirmKind === "complete"
                ? "确认任务已完成？"
                : confirmKind === "reopen"
                  ? "高风险提醒：确认重开任务？"
                  : "确认取消该任务？"}
            </h3>

            {confirmKind === "complete" && (
              <p className="mt-2 text-sm leading-relaxed text-slate-300">
                确认后任务将进入终态“已完成”，系统会为发单人与中选打手各累加 1
                次完成单数，并开放双向互评窗口（不可撤回）。
              </p>
            )}

            {confirmKind === "reopen" && (
              <div className="mt-2 space-y-2 text-sm leading-relaxed text-amber-100">
                <p>
                  <strong>隐私提示：</strong>
                  原中选打手已经查看过你的联系方式。如果双方沟通出现纠纷，请先在站外妥善处理或更换联系方式后再重开。
                </p>
                <p className="text-xs text-slate-400">
                  单条任务最多重开 2 次（当前已重开 {task.reopen_count} 次），重开后原中选记录将关闭，所有玩家可重新提交申请。
                </p>
              </div>
            )}

            {confirmKind === "cancel" && (
              <p className="mt-2 text-sm leading-relaxed text-slate-300">
                取消后任务将进入终态“已取消”，所有未结束申请将自动关闭且不可恢复。
                {task.status === "IN_PROGRESS" && "（匹配后取消会被记入发单异常统计。）"}
              </p>
            )}

            <div className="mt-5 flex flex-col-reverse gap-2.5 sm:flex-row sm:justify-end">
              <button
                type="button"
                disabled={isBusy}
                onClick={() => setConfirmKind(null)}
                className="rounded-xl border border-slate-700 px-4 py-2.5 text-xs font-medium text-slate-300 hover:bg-slate-800 sm:py-2"
              >
                返回
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => {
                  if (confirmKind === "complete") completeMutation.mutate();
                  else if (confirmKind === "reopen") reopenMutation.mutate();
                  else cancelMutation.mutate();
                }}
                className={`rounded-xl px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50 sm:py-2 ${
                  confirmKind === "complete"
                    ? "bg-emerald-600 hover:bg-emerald-500"
                    : confirmKind === "reopen"
                      ? "bg-amber-600 hover:bg-amber-500"
                      : "bg-rose-600 hover:bg-rose-500"
                }`}
              >
                {isBusy ? "处理中…" : "确认执行"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
