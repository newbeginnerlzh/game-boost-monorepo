import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import {
  adminBanUser,
  adminDismissReport,
  adminForceRemoveTask,
  adminUnbanUser,
  fetchAdminAuditLogs,
  fetchAdminReports,
  fetchAdminUsers,
  type ReportHandleStatus,
} from "../api/admin";
import { ApiError } from "../api/client";
import { AdminGamesPanel } from "../components/admin/AdminGamesPanel";
import { StatusPill } from "../components/StatusPill";
import { useToast } from "../components/ToastProvider";
import { useAuth } from "../context/AuthContext";

type AdminTab = "reports" | "users" | "games" | "audit";

function formatDateTime(raw: string): string {
  const normalized = /[zZ]|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AdminPage() {
  const { user, isLoading } = useAuth();
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<AdminTab>("reports");
  const [reportFilter, setReportFilter] = useState<ReportHandleStatus | "">("PENDING");
  const [userKeywordInput, setUserKeywordInput] = useState("");
  const [userKeyword, setUserKeyword] = useState("");

  const isAdmin = user?.role === "ADMIN";

  const reportsQuery = useQuery({
    queryKey: ["admin-reports", reportFilter],
    queryFn: () =>
      fetchAdminReports({
        handle_status: reportFilter || undefined,
        page_size: 30,
      }),
    enabled: isAdmin && activeTab === "reports",
  });

  const usersQuery = useQuery({
    queryKey: ["admin-users", userKeyword],
    queryFn: () => fetchAdminUsers({ keyword: userKeyword || undefined, page_size: 30 }),
    enabled: isAdmin && activeTab === "users",
  });

  const auditQuery = useQuery({
    queryKey: ["admin-audit-logs"],
    queryFn: () => fetchAdminAuditLogs({ page_size: 40 }),
    enabled: isAdmin && activeTab === "audit",
  });

  const refreshAdmin = () => {
    void queryClient.invalidateQueries({ queryKey: ["admin-reports"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-audit-logs"] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
  };

  const dismissMutation = useMutation({
    mutationFn: ({ id, note }: { id: number; note: string }) => adminDismissReport(id, note),
    onSuccess: (res) => {
      refreshAdmin();
      showToast(res.message, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "操作失败", "error"),
  });

  const removeTaskMutation = useMutation({
    mutationFn: ({ taskId, note }: { taskId: number; note: string }) =>
      adminForceRemoveTask(taskId, note),
    onSuccess: (res) => {
      refreshAdmin();
      showToast(res.message, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "下架失败", "error"),
  });

  const banMutation = useMutation({
    mutationFn: ({ userId, note }: { userId: number; note: string }) => adminBanUser(userId, note),
    onSuccess: (res) => {
      refreshAdmin();
      showToast(res.message, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "封禁失败", "error"),
  });

  const unbanMutation = useMutation({
    mutationFn: ({ userId, note }: { userId: number; note: string }) =>
      adminUnbanUser(userId, note),
    onSuccess: (res) => {
      refreshAdmin();
      showToast(res.message, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "解封失败", "error"),
  });

  if (isLoading) {
    return <p className="py-12 text-center text-sm text-slate-400">校验管理员权限中…</p>;
  }

  if (!user) {
    return <Navigate to="/auth?redirect=/admin" replace />;
  }

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-xl rounded-2xl border border-rose-500/40 bg-rose-500/10 p-8 text-center">
        <h1 className="text-lg font-bold text-rose-200">无权访问管理后台</h1>
        <p className="mt-2 text-sm text-slate-300">此页面仅对平台管理员开放。</p>
        <Link
          to="/"
          className="mt-4 inline-block rounded-xl bg-slate-800 px-4 py-2 text-xs font-medium text-white hover:bg-slate-700"
        >
          返回任务大厅
        </Link>
      </div>
    );
  }

  const handleUserSearch = (e: FormEvent) => {
    e.preventDefault();
    setUserKeyword(userKeywordInput.trim());
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/80 p-6 sm:flex-row sm:items-center">
        <div>
          <span className="rounded bg-amber-500/15 px-2 py-0.5 text-xs font-semibold text-amber-300">
            ADMIN CONSOLE
          </span>
          <h1 className="mt-2 text-2xl font-bold text-white">极简风控与审核后台</h1>
          <p className="mt-1 text-xs text-slate-400">
            所有驳回举报、强制下架与封禁/解封动作均自动写入不可篡改审计日志。
          </p>
        </div>

        <div className="grid w-full grid-cols-2 gap-1 rounded-xl border border-slate-800 bg-slate-950 p-1 sm:inline-flex sm:w-auto sm:gap-0">
          <TabBtn active={activeTab === "reports"} onClick={() => setActiveTab("reports")} label="举报工单" />
          <TabBtn active={activeTab === "users"} onClick={() => setActiveTab("users")} label="用户封禁" />
          <TabBtn active={activeTab === "games"} onClick={() => setActiveTab("games")} label="游戏区服字典" />
          <TabBtn active={activeTab === "audit"} onClick={() => setActiveTab("audit")} label="审计日志" />
        </div>
      </header>

      {/* Reports Queue */}
      {activeTab === "reports" && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["PENDING", "待处理"],
                  ["ACTION_TAKEN", "已下架处理"],
                  ["DISMISSED", "已驳回"],
                  ["", "全部工单"],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={label}
                  type="button"
                  onClick={() => setReportFilter(val)}
                  className={`rounded-lg px-3 py-1 text-xs font-medium ${
                    reportFilter === val
                      ? "bg-indigo-600 text-white"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <span className="text-xs text-slate-400">
              共 {reportsQuery.data?.meta.total ?? 0} 条记录
            </span>
          </div>

          {reportsQuery.isPending ? (
            <p className="py-8 text-center text-sm text-slate-400">加载举报工单中…</p>
          ) : reportsQuery.isError ? (
            <p className="py-8 text-center text-sm text-rose-300">{reportsQuery.error.message}</p>
          ) : reportsQuery.data.items.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-400">当前筛选下暂无举报工单。</p>
          ) : (
            <div className="mt-4 space-y-3">
              {reportsQuery.data.items.map((rep) => (
                <div
                  key={rep.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        to={`/tasks/${rep.target_task_id}`}
                        className="font-semibold text-white hover:text-indigo-300"
                      >
                        #{rep.target_task_id} {rep.task_title}
                      </Link>
                      <StatusPill status={rep.task_status} />
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-amber-300">
                        可见性：{rep.task_visibility}
                      </span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                        有效待审举报：{rep.valid_pending_report_count} 人
                      </span>
                    </div>
                    <span className="text-xs text-slate-500">{formatDateTime(rep.created_at)}</span>
                  </div>

                  <p className="mt-2 text-sm text-rose-200">举报理由：{rep.reason}</p>
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                    <div>
                      发单人：
                      <Link to={`/users/${rep.poster_id}`} className="text-indigo-300 hover:underline">
                        {rep.poster_nickname}
                      </Link>{" "}
                      · 举报人：
                      <Link to={`/users/${rep.reporter_id}`} className="text-slate-200 hover:underline">
                        {rep.reporter_nickname}
                      </Link>
                      {!rep.reporter_account_age_ok && (
                        <span className="ml-1.5 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          注册不足24h
                        </span>
                      )}
                    </div>

                    {rep.handle_status === "PENDING" && (
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={dismissMutation.isPending}
                          onClick={() => {
                            const note = window.prompt("驳回说明（可选）：", "核实无违规") ?? "";
                            dismissMutation.mutate({ id: rep.id, note });
                          }}
                          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs text-emerald-200 hover:bg-emerald-500/20"
                        >
                          驳回并恢复可见
                        </button>
                        <button
                          type="button"
                          disabled={removeTaskMutation.isPending}
                          onClick={() => {
                            const note =
                              window.prompt("强制下架理由：", "确认违规强制下架") ?? "违规下架";
                            removeTaskMutation.mutate({ taskId: rep.target_task_id, note });
                          }}
                          className="rounded-lg bg-rose-600 px-3 py-1 text-xs font-medium text-white hover:bg-rose-500"
                        >
                          强制下架任务
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Users Ban Management */}
      {activeTab === "users" && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
          <form onSubmit={handleUserSearch} className="flex flex-wrap gap-2 border-b border-slate-800 pb-4">
            <input
              type="search"
              value={userKeywordInput}
              onChange={(e) => setUserKeywordInput(e.target.value)}
              placeholder="按用户名或昵称搜索用户…"
              className="w-full max-w-sm rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-xl bg-slate-800 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
            >
              搜索
            </button>
          </form>

          {usersQuery.isPending ? (
            <p className="py-8 text-center text-sm text-slate-400">加载用户列表中…</p>
          ) : usersQuery.isError ? (
            <p className="py-8 text-center text-sm text-rose-300">{usersQuery.error.message}</p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="border-b border-slate-800 text-xs text-slate-400">
                  <tr>
                    <th className="py-2.5 pr-3">用户</th>
                    <th className="py-2.5 pr-3">状态</th>
                    <th className="py-2.5 pr-3">发单 / 接单完成</th>
                    <th className="py-2.5 pr-3">好 / 差评</th>
                    <th className="py-2.5 text-right">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {usersQuery.data.items.map((u) => (
                    <tr key={u.id}>
                      <td className="py-3 pr-3">
                        <Link
                          to={`/users/${u.id}`}
                          className="font-medium text-white hover:text-indigo-300"
                        >
                          {u.nickname}
                        </Link>
                        <div className="text-xs text-slate-500">
                          @{u.username} · #{u.id}
                        </div>
                      </td>
                      <td className="py-3 pr-3 text-xs">
                        {u.is_banned ? (
                          <span className="rounded-full bg-rose-500/20 px-2 py-0.5 text-rose-200">
                            已封禁
                          </span>
                        ) : u.role === "ADMIN" ? (
                          <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-amber-200">
                            管理员
                          </span>
                        ) : (
                          <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                            正常
                          </span>
                        )}
                      </td>
                      <td className="py-3 pr-3 text-xs text-slate-300">
                        {u.completed_as_poster} / {u.completed_as_booster}
                      </td>
                      <td className="py-3 pr-3 text-xs text-slate-300">
                        {u.good_review_count} / {u.bad_review_count}
                      </td>
                      <td className="py-3 text-right">
                        {u.role !== "ADMIN" &&
                          (u.is_banned ? (
                            <button
                              type="button"
                              disabled={unbanMutation.isPending}
                              onClick={() => {
                                const note = window.prompt("解封说明：", "申诉通过") ?? "";
                                unbanMutation.mutate({ userId: u.id, note });
                              }}
                              className="rounded-lg border border-emerald-500/40 px-3 py-1 text-xs text-emerald-300 hover:bg-emerald-500/10"
                            >
                              解封
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={banMutation.isPending}
                              onClick={() => {
                                const note = window.prompt(
                                  `确认封禁 ${u.nickname}（将即时失效其登录态并联动下架其招募中任务）？请输入封禁原因：`,
                                  "核实违规"
                                );
                                if (note !== null) {
                                  banMutation.mutate({ userId: u.id, note });
                                }
                              }}
                              className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1 text-xs text-rose-200 hover:bg-rose-500/20"
                            >
                              封禁账号
                            </button>
                          ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Game & Server Dictionary CRUD */}
      {activeTab === "games" && <AdminGamesPanel />}

      {/* Immutable Audit Logs */}
      {activeTab === "audit" && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">不可变操作审计流水（最新 40 条）</h2>
            <span className="text-xs text-slate-400">共 {auditQuery.data?.meta.total ?? 0} 条</span>
          </div>

          {auditQuery.isPending ? (
            <p className="py-8 text-center text-sm text-slate-400">加载审计日志中…</p>
          ) : auditQuery.isError ? (
            <p className="py-8 text-center text-sm text-rose-300">{auditQuery.error.message}</p>
          ) : auditQuery.data.items.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-400">暂无审计日志记录。</p>
          ) : (
            <div className="space-y-2.5">
              {auditQuery.data.items.map((log) => (
                <div
                  key={log.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded px-2 py-0.5 font-semibold ${
                          log.actor_type === "SYSTEM"
                            ? "bg-amber-500/15 text-amber-300"
                            : "bg-indigo-500/15 text-indigo-300"
                        }`}
                      >
                        {log.actor_type}
                      </span>
                      <code className="font-semibold text-white">{log.action}</code>
                      <span className="text-slate-400">
                        目标：{log.target_type} #{log.target_id}
                      </span>
                      {log.actor_nickname && (
                        <span className="text-slate-400">操作人：{log.actor_nickname}</span>
                      )}
                    </div>
                    <span className="text-slate-500">{formatDateTime(log.created_at)}</span>
                  </div>
                  {log.detail && (
                    <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900/90 p-2 text-[11px] text-slate-300">
                      {JSON.stringify(log.detail)}
                    </pre>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function TabBtn({
  active,
  onClick,
  label,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-lg px-3.5 py-1.5 text-xs font-medium transition ${
        active ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
      }`}
    >
      {label}
    </button>
  );
}
