import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchTaskDetail } from "../api/tasks";
import { StatusPill } from "../components/StatusPill";
import { ApplicantPanel } from "../components/task/ApplicantPanel";
import { MatchedContactBox } from "../components/task/MatchedContactBox";
import { PosterLifecycleBar } from "../components/task/PosterLifecycleBar";
import { PosterReviewList } from "../components/task/PosterReviewList";
import { ReportModal } from "../components/task/ReportModal";
import { ReviewModal } from "../components/task/ReviewModal";

const ROLE_LABELS: Record<string, string> = {
  GUEST: "游客视角",
  STRANGER: "未申请玩家",
  APPLICANT: "已申请打手",
  MATCHED_BOOSTER: "中选打手",
  POSTER: "发单人本人",
  ADMIN: "管理员视角",
};

function formatUtcTimestamp(raw: string): string {
  const normalized = /[zZ]|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function TaskDetailPage() {
  const { id } = useParams();
  const taskId = Number(id);
  const [showReviewModal, setShowReviewModal] = useState(false);
  const [showReportModal, setShowReportModal] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => fetchTaskDetail(taskId),
    enabled: Number.isFinite(taskId) && taskId > 0,
    retry: false,
  });

  if (detailQuery.isPending) {
    return <p className="py-12 text-center text-sm text-slate-400">加载任务详情中…</p>;
  }

  if (detailQuery.isError) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center">
        <p className="text-sm text-rose-200">{detailQuery.error.message}</p>
        <Link
          to="/"
          className="mt-4 inline-block rounded-lg bg-slate-800 px-4 py-2 text-xs font-medium text-white hover:bg-slate-700"
        >
          返回任务大厅
        </Link>
      </div>
    );
  }

  const detail = detailQuery.data;
  const { task, viewer_role, allowed_actions, matched_contact } = detail;
  const canReview = allowed_actions.includes("review");
  const canReport = allowed_actions.includes("report");
  const taskReviews = detail.task_reviews ?? [];

  const reviewTargetNickname =
    viewer_role === "POSTER"
      ? (detail.matched_booster_nickname ?? "中选打手")
      : task.poster_nickname;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
        <div className="flex items-center gap-4">
          <Link to="/" className="hover:text-slate-200">
            ← 返回任务大厅
          </Link>
          {viewer_role !== "GUEST" && (
            <Link to="/me" className="hover:text-slate-200">
              个人中心
            </Link>
          )}
        </div>
        <div className="flex items-center gap-2">
          {canReport && (
            <button
              type="button"
              onClick={() => setShowReportModal(true)}
              className="rounded-md border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-xs text-rose-200 transition hover:bg-rose-500/20"
            >
              举报任务
            </button>
          )}
          <span className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-300">
            当前身份：{ROLE_LABELS[viewer_role] ?? viewer_role}
          </span>
        </div>
      </div>

      {task.visibility !== "VISIBLE" && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          当前任务可见性状态为 <strong>{task.visibility}</strong>（已从公开大厅隐藏）。
        </div>
      )}

      {/* Unlocked Contact Box — ONLY rendered when backend authorizes & populates matched_contact */}
      {matched_contact && (
        <MatchedContactBox
          contact={matched_contact}
          posterNickname={task.poster_nickname}
          boosterNickname={detail.matched_booster_nickname ?? null}
          counterpartyIsBanned={detail.counterparty_is_banned ?? false}
        />
      )}

      {/* Task Main Card */}
      <article className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="rounded-md bg-slate-800 px-3 py-1 text-xs font-medium text-indigo-300">
            {task.game_name} · {task.server_name}
          </span>
          <div className="flex items-center gap-2">
            {task.reopen_count > 0 && (
              <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs text-amber-300">
                重开 {task.reopen_count} 次
              </span>
            )}
            <StatusPill status={task.status} />
          </div>
        </div>

        <h1 className="mt-4 text-2xl font-bold text-white">{task.title}</h1>

        <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-slate-400">
          <span>
            发单人：
            <Link
              to={`/users/${task.poster_id}`}
              className="font-semibold text-indigo-300 hover:text-indigo-200 hover:underline"
            >
              {task.poster_nickname}
            </Link>
          </span>
          <span>
            参考报酬：<strong className="text-amber-300">{task.reward_note}</strong>
          </span>
          {detail.matched_booster_id && detail.matched_booster_nickname && (
            <span>
              中选打手：
              <Link
                to={`/users/${detail.matched_booster_id}`}
                className="font-semibold text-emerald-300 hover:text-emerald-200 hover:underline"
              >
                {detail.matched_booster_nickname}
              </Link>
            </span>
          )}
          <span className="text-xs text-slate-500">
            发布于 {formatUtcTimestamp(task.created_at)}
          </span>
        </div>

        <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-sm leading-relaxed whitespace-pre-wrap text-slate-200">
          {task.description}
        </div>

        {viewer_role === "POSTER" && <PosterLifecycleBar detail={detail} />}
      </article>

      {/* Role-specific interactive panels */}
      {viewer_role === "POSTER" && (
        <PosterReviewList
          taskId={task.id}
          canAccept={allowed_actions.includes("accept_applicant")}
        />
      )}

      {viewer_role !== "POSTER" && <ApplicantPanel detail={detail} />}

      {/* Completed task bidirectional review panel */}
      {task.status === "COMPLETED" && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">双方互评记录</h2>
              <p className="mt-0.5 text-xs text-slate-400">
                仅已完成任务的发单人与中选打手可各评价 1 次，评价同步计入公开信用档案。
              </p>
            </div>
            {canReview ? (
              <button
                type="button"
                onClick={() => setShowReviewModal(true)}
                className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                评价对方（{reviewTargetNickname}）
              </button>
            ) : detail.my_review_submitted ? (
              <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
                你已完成评价
              </span>
            ) : null}
          </div>

          {taskReviews.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">当事双方暂未发表评价。</p>
          ) : (
            <div className="mt-4 space-y-2.5">
              {taskReviews.map((rev) => (
                <div
                  key={rev.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-sm"
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          rev.rating === "GOOD"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-rose-500/15 text-rose-300"
                        }`}
                      >
                        {rev.rating === "GOOD" ? "👍 好评" : "👎 差评"}
                      </span>
                      <Link
                        to={`/users/${rev.reviewer_id}`}
                        className="font-medium text-slate-200 hover:text-indigo-300"
                      >
                        {rev.reviewer_nickname}
                      </Link>
                    </div>
                    <span className="text-slate-500">{formatUtcTimestamp(rev.created_at)}</span>
                  </div>
                  <p className="mt-2 text-slate-300">
                    {rev.comment || <span className="text-slate-500">（未填写文字评语）</span>}
                  </p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {showReviewModal && (
        <ReviewModal
          taskId={task.id}
          counterpartyNickname={reviewTargetNickname}
          onClose={() => setShowReviewModal(false)}
        />
      )}

      {showReportModal && (
        <ReportModal taskId={task.id} onClose={() => setShowReportModal(false)} />
      )}
    </div>
  );
}
