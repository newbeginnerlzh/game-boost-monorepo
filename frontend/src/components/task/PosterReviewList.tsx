import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import {
  acceptTaskApplication,
  fetchTaskApplications,
  type PosterApplicationItemOut,
} from "../../api/matching";
import { ApplicationStatusPill } from "../ApplicationStatusPill";
import { useToast } from "../ToastProvider";

interface PosterReviewListProps {
  taskId: number;
  canAccept: boolean;
}

function formatGoodRate(good: number, bad: number): string {
  const total = good + bad;
  if (total === 0) return "暂无评价";
  return `${Math.round((good / total) * 100)}% (${good}好/${bad}差)`;
}

export function PosterReviewList({ taskId, canAccept }: PosterReviewListProps) {
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const [confirmApp, setConfirmApp] = useState<PosterApplicationItemOut | null>(null);

  const appsQuery = useQuery({
    queryKey: ["task-applications", taskId],
    queryFn: () => fetchTaskApplications(taskId),
  });

  const acceptMutation = useMutation({
    mutationFn: (applicationId: number) => acceptTaskApplication(taskId, applicationId),
    onSuccess: (updatedDetail) => {
      setConfirmApp(null);
      queryClient.setQueryData(["task", taskId], updatedDetail);
      void queryClient.invalidateQueries({ queryKey: ["task-applications", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["me-tasks"] });
      showToast("已选定打手！双方联系方式已在上方解锁", "success");
    },
    onError: (err) => {
      setConfirmApp(null);
      const msg = err instanceof ApiError ? err.message : "选定打手失败";
      showToast(msg, "error");
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["task-applications", taskId] });
    },
  });

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-white">收到的接单申请（仅你可见）</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            列表中隐藏了打手联系方式；点击“选定此打手”后系统会原子锁定唯一人选并自动婉拒其余申请。
          </p>
        </div>
        {appsQuery.isSuccess && (
          <span className="rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-300">
            共 {appsQuery.data.length} 条记录
          </span>
        )}
      </div>

      {appsQuery.isPending ? (
        <p className="mt-4 text-sm text-slate-400">加载申请列表中…</p>
      ) : appsQuery.isError ? (
        <p className="mt-4 text-sm text-rose-300">{appsQuery.error.message}</p>
      ) : appsQuery.data.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-800 bg-slate-950/50 py-8 text-center text-sm text-slate-400">
          暂时还没有打手申请该任务，请稍候刷新查看。
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {appsQuery.data.map((app) => (
            <div
              key={app.id}
              className={`rounded-xl border p-4 ${
                app.status === "ACCEPTED"
                  ? "border-emerald-500/40 bg-emerald-500/10"
                  : "border-slate-800 bg-slate-950/60"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/users/${app.applicant_id}`}
                    className="font-semibold text-white transition hover:text-indigo-300 hover:underline"
                  >
                    {app.applicant_nickname}
                  </Link>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                    接单完成 {app.applicant_completed_as_booster} 单
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                    好评率：{formatGoodRate(app.applicant_good_review_count, app.applicant_bad_review_count)}
                  </span>
                </div>
                <ApplicationStatusPill status={app.status} closeReason={app.close_reason} />
              </div>

              <p className="mt-2.5 text-sm leading-relaxed text-slate-300">{app.pitch_message}</p>

              {canAccept && app.status === "PENDING" && (
                <div className="mt-3 flex justify-end">
                  <button
                    type="button"
                    disabled={acceptMutation.isPending}
                    onClick={() => setConfirmApp(app)}
                    className="rounded-xl bg-indigo-600 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                  >
                    选定此打手
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {confirmApp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-white">确认选定打手？</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">
              你将选定 <strong className="text-white">{confirmApp.applicant_nickname}</strong>{" "}
              承接此任务。确认后：
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
              <li>任务进入“进行中”状态，核心需求与报酬将被锁定不可修改；</li>
              <li>你的私密联系方式将立即向该打手展示，你也会看到对方联系方式；</li>
              <li>其余待选申请将自动标记为“未中选”。</li>
            </ul>
            <div className="mt-5 flex justify-end gap-2.5">
              <button
                type="button"
                disabled={acceptMutation.isPending}
                onClick={() => setConfirmApp(null)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
              >
                取消
              </button>
              <button
                type="button"
                disabled={acceptMutation.isPending}
                onClick={() => acceptMutation.mutate(confirmApp.id)}
                className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {acceptMutation.isPending ? "锁定中…" : "确认选定并解锁联系方式"}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
