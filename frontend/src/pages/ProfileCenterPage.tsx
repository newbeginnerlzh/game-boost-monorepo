import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  cancelTask,
  fetchMyApplications,
  fetchMyTasks,
  withdrawApplication,
  type ApplicationStatus,
  type TaskStatus,
} from "../api/matching";
import { ApplicationStatusPill } from "../components/ApplicationStatusPill";
import { AccountSettingsPanel } from "../components/profile/AccountSettingsPanel";
import { StatusPill } from "../components/StatusPill";
import { useToast } from "../components/ToastProvider";
import { useAuth } from "../context/AuthContext";

type CenterTab = "tasks" | "applications" | "settings";

const TASK_TABS: Array<{ value: TaskStatus | ""; label: string }> = [
  { value: "", label: "全部" },
  { value: "OPEN", label: "招募中" },
  { value: "IN_PROGRESS", label: "进行中" },
  { value: "COMPLETED", label: "已完成" },
  { value: "CANCELLED", label: "已取消" },
];

const APP_TABS: Array<{ value: ApplicationStatus | ""; label: string }> = [
  { value: "", label: "全部" },
  { value: "PENDING", label: "待选定" },
  { value: "ACCEPTED", label: "已中选" },
  { value: "REJECTED", label: "未中选/已关闭" },
  { value: "WITHDRAWN", label: "已撤回" },
];

export function ProfileCenterPage() {
  const { user, isAuthenticated, isLoading } = useAuth();
  const location = useLocation();
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<CenterTab>("tasks");
  const [taskStatus, setTaskStatus] = useState<TaskStatus | "">("");
  const [appStatus, setAppStatus] = useState<ApplicationStatus | "">("");

  const myTasksQuery = useQuery({
    queryKey: ["me-tasks", { status: taskStatus || undefined }],
    queryFn: () => fetchMyTasks({ status: taskStatus || undefined, page_size: 30 }),
    enabled: isAuthenticated && activeTab === "tasks",
  });

  const myAppsQuery = useQuery({
    queryKey: ["me-applications", { status: appStatus || undefined }],
    queryFn: () => fetchMyApplications({ status: appStatus || undefined, page_size: 30 }),
    enabled: isAuthenticated && activeTab === "applications",
  });

  const withdrawMutation = useMutation({
    mutationFn: withdrawApplication,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["me-applications"] });
      void queryClient.invalidateQueries({ queryKey: ["task"] });
      showToast("已撤回接单申请", "info");
    },
    onError: (err) => {
      showToast(err instanceof ApiError ? err.message : "撤回失败", "error");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: cancelTask,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["me-tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      showToast("任务已取消", "info");
    },
    onError: (err) => {
      showToast(err instanceof ApiError ? err.message : "取消任务失败", "error");
    },
  });

  if (isLoading) {
    return <p className="py-12 text-center text-sm text-slate-400">加载个人中心中…</p>;
  }

  if (!isAuthenticated || !user) {
    return <Navigate to={`/auth?redirect=${encodeURIComponent(location.pathname)}`} replace />;
  }

  const totalReviews = user.good_review_count + user.bad_review_count;
  const goodRateText =
    totalReviews === 0
      ? "暂无评价"
      : `${Math.round((user.good_review_count / totalReviews) * 100)}%`;

  return (
    <div className="space-y-6">
      {/* User Summary */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold text-white">{user.nickname}</h1>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
                @{user.username}
              </span>
              <Link
                to={`/users/${user.id}`}
                className="text-xs text-indigo-400 hover:text-indigo-300 hover:underline"
              >
                查看我的公开信用页 →
              </Link>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              在此集中管理你的发单进度、待审打手申请与历史接单记录。
            </p>
          </div>
          <Link
            to="/tasks/new"
            className="inline-flex shrink-0 items-center justify-center rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500"
          >
            + 发布新任务
          </Link>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <StatCard label="发单完成" value={`${user.completed_as_poster} 单`} />
          <StatCard label="接单完成" value={`${user.completed_as_booster} 单`} />
          <StatCard label="好评率" value={goodRateText} />
          <StatCard label="评价统计" value={`${user.good_review_count} 好 / ${user.bad_review_count} 差`} />
        </div>
      </section>

      {/* Main Tabs */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            <button
              type="button"
              onClick={() => setActiveTab("tasks")}
              className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
                activeTab === "tasks"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              我发布的任务
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("applications")}
              className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
                activeTab === "applications"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              我的接单申请
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("settings")}
              className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
                activeTab === "settings"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              账号与密码
            </button>
          </div>

          {activeTab !== "settings" && (
            <div className="flex flex-wrap gap-1.5">
              {activeTab === "tasks"
                ? TASK_TABS.map((t) => (
                    <button
                      key={t.label}
                      type="button"
                      onClick={() => setTaskStatus(t.value)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                        taskStatus === t.value
                          ? "bg-slate-700 text-white"
                          : "bg-slate-800/70 text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))
                : APP_TABS.map((t) => (
                    <button
                      key={t.label}
                      type="button"
                      onClick={() => setAppStatus(t.value)}
                      className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                        appStatus === t.value
                          ? "bg-slate-700 text-white"
                          : "bg-slate-800/70 text-slate-400 hover:text-slate-200"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
            </div>
          )}
        </div>

        {/* My Posted Tasks */}
        {activeTab === "tasks" && (
          <div className="mt-4 space-y-3">
            {myTasksQuery.isPending ? (
              <p className="py-8 text-center text-sm text-slate-400">加载我的发单中…</p>
            ) : myTasksQuery.isError ? (
              <p className="py-8 text-center text-sm text-rose-300">{myTasksQuery.error.message}</p>
            ) : myTasksQuery.data.items.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-400">暂无符合条件的发单记录。</p>
            ) : (
              myTasksQuery.data.items.map((item) => (
                <div
                  key={item.task.id}
                  className="flex flex-col justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-indigo-300">
                        {item.task.game_name} · {item.task.server_name}
                      </span>
                      <StatusPill status={item.task.status} />
                      {item.task.status === "OPEN" && item.pending_application_count > 0 && (
                        <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-xs font-medium text-amber-300">
                          {item.pending_application_count} 位打手待选
                        </span>
                      )}
                      {item.matched_booster_nickname && (
                        <span className="text-xs text-emerald-300">
                          打手：{item.matched_booster_nickname}
                        </span>
                      )}
                    </div>
                    <Link
                      to={`/tasks/${item.task.id}`}
                      className="block text-base font-semibold text-white hover:text-indigo-300"
                    >
                      {item.task.title}
                    </Link>
                    <p className="text-xs text-slate-400">报酬：{item.task.reward_note}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/tasks/${item.task.id}`}
                      className="rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
                    >
                      {item.task.status === "OPEN" ? "去挑人 / 管理" : "查看详情"}
                    </Link>
                    {item.task.status === "OPEN" && (
                      <>
                        <Link
                          to={`/tasks/${item.task.id}/edit`}
                          className="rounded-xl border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                        >
                          编辑
                        </Link>
                        <button
                          type="button"
                          disabled={cancelMutation.isPending}
                          onClick={() => {
                            if (window.confirm("确定要取消该任务吗？取消后不可恢复。")) {
                              cancelMutation.mutate(item.task.id);
                            }
                          }}
                          className="rounded-xl border border-rose-500/40 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-500/10"
                        >
                          取消
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* My Applications */}
        {activeTab === "applications" && (
          <div className="mt-4 space-y-3">
            {myAppsQuery.isPending ? (
              <p className="py-8 text-center text-sm text-slate-400">加载我的申请中…</p>
            ) : myAppsQuery.isError ? (
              <p className="py-8 text-center text-sm text-rose-300">{myAppsQuery.error.message}</p>
            ) : myAppsQuery.data.items.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-400">暂无符合条件的接单申请。</p>
            ) : (
              myAppsQuery.data.items.map((app) => (
                <div
                  key={app.id}
                  className="flex flex-col justify-between gap-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-indigo-300">
                        {app.game_name} · {app.server_name}
                      </span>
                      <StatusPill status={app.task_status} />
                      <ApplicationStatusPill status={app.status} closeReason={app.close_reason} />
                    </div>
                    <Link
                      to={`/tasks/${app.task_id}`}
                      className="block text-base font-semibold text-white hover:text-indigo-300"
                    >
                      {app.task_title}
                    </Link>
                    <p className="text-xs text-slate-400">
                      发单人：{app.poster_nickname} · 报酬：{app.reward_note}
                    </p>
                    <p className="text-xs text-slate-500">我的自荐：{app.pitch_message}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/tasks/${app.task_id}`}
                      className="rounded-xl bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
                    >
                      {app.status === "ACCEPTED" ? "查看解锁联系方式" : "进入详情"}
                    </Link>
                    {app.status === "PENDING" && (
                      <button
                        type="button"
                        disabled={withdrawMutation.isPending}
                        onClick={() => withdrawMutation.mutate(app.id)}
                        className="rounded-xl border border-rose-500/40 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-500/10 disabled:opacity-50"
                      >
                        撤回申请
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
        {/* Account Settings (Nickname & Password) */}
        {activeTab === "settings" && <AccountSettingsPanel key={user.nickname} user={user} />}
      </section>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="mt-1 text-lg font-bold text-white">{value}</div>
    </div>
  );
}
