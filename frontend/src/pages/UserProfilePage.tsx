import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchUserPublicProfile } from "../api/reviews";

function formatDate(raw: string): string {
  const normalized = /[zZ]|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" });
}

export function UserProfilePage() {
  const { id } = useParams();
  const userId = Number(id);
  const [page, setPage] = useState(1);

  const profileQuery = useQuery({
    queryKey: ["user-profile", userId, page],
    queryFn: () => fetchUserPublicProfile(userId, page, 10),
    enabled: Number.isFinite(userId) && userId > 0,
    retry: false,
  });

  if (profileQuery.isPending) {
    return <p className="py-12 text-center text-sm text-slate-400">加载公开信用档案中…</p>;
  }

  if (profileQuery.isError) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center">
        <p className="text-sm text-rose-200">{profileQuery.error.message}</p>
        <Link
          to="/"
          className="mt-4 inline-block rounded-lg bg-slate-800 px-4 py-2 text-xs font-medium text-white hover:bg-slate-700"
        >
          返回任务大厅
        </Link>
      </div>
    );
  }

  const profile = profileQuery.data;
  const totalPages = Math.max(1, Math.ceil(profile.reviews_meta.total / profile.reviews_meta.page_size));

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="text-xs text-slate-400">
        <Link to="/" className="hover:text-slate-200">
          ← 返回任务大厅
        </Link>
      </div>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold text-white">{profile.nickname}</h1>
              {profile.role === "ADMIN" && (
                <span className="rounded bg-amber-500/15 px-2 py-0.5 text-xs font-semibold text-amber-300">
                  平台管理员
                </span>
              )}
              {profile.is_banned && (
                <span className="rounded-full border border-rose-500/50 bg-rose-500/20 px-2.5 py-0.5 text-xs font-semibold text-rose-200">
                  账号已封禁 · 高风险
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              注册日期：{formatDate(profile.created_at)} · 用户 ID #{profile.id}
            </p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-5">
          <MetricBox label="发单完成" value={`${profile.completed_as_poster} 单`} />
          <MetricBox label="接单完成" value={`${profile.completed_as_booster} 单`} />
          <MetricBox
            label="综合好评率"
            value={profile.good_rate == null ? "暂无评价" : `${profile.good_rate}%`}
            highlight={profile.good_rate != null && profile.good_rate >= 90}
          />
          <MetricBox
            label="好评 / 差评"
            value={`${profile.good_review_count} / ${profile.bad_review_count}`}
          />
          <MetricBox
            label="匹配后取消/重开"
            value={`${profile.cancel_after_match_count} 次`}
            warn={profile.cancel_after_match_count >= 2}
            spanFullOnMobile
          />
        </div>
      </section>

      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">历史收到的评价</h2>
          <span className="text-xs text-slate-400">共 {profile.reviews_meta.total} 条</span>
        </div>

        {profile.reviews.length === 0 ? (
          <div className="mt-4 rounded-xl border border-dashed border-slate-800 bg-slate-950/50 py-10 text-center text-sm text-slate-400">
            该用户暂无历史互评记录。
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {profile.reviews.map((rev) => (
              <div
                key={rev.id}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-semibold ${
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
                    <span className="text-slate-500">·</span>
                    <Link
                      to={`/tasks/${rev.task_id}`}
                      className="text-indigo-300 hover:text-indigo-200"
                    >
                      {rev.game_name} ({rev.server_name}) - {rev.task_title}
                    </Link>
                  </div>
                  <span className="text-xs text-slate-500">{formatDate(rev.created_at)}</span>
                </div>
                <p className="mt-2 text-sm text-slate-300">
                  {rev.comment || <span className="text-slate-500">（对方未填写文字评语）</span>}
                </p>
              </div>
            ))}

            {totalPages > 1 && (
              <div className="flex items-center justify-center gap-3 pt-3">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 disabled:opacity-40"
                >
                  上一页
                </button>
                <span className="text-xs text-slate-400">
                  第 {page} / {totalPages} 页
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 disabled:opacity-40"
                >
                  下一页
                </button>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

function MetricBox({
  label,
  value,
  highlight,
  warn,
  spanFullOnMobile,
}: {
  label: string;
  value: string;
  highlight?: boolean;
  warn?: boolean;
  spanFullOnMobile?: boolean;
}) {
  return (
    <div
      className={`rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 ${
        spanFullOnMobile ? "col-span-2 sm:col-span-1" : ""
      }`}
    >
      <div className="text-xs text-slate-400">{label}</div>
      <div
        className={`mt-1 text-lg font-bold ${
          warn ? "text-amber-300" : highlight ? "text-emerald-300" : "text-white"
        }`}
      >
        {value}
      </div>
    </div>
  );
}
