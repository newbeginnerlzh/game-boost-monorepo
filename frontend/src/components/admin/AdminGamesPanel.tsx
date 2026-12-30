import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  adminCreateGameOption,
  adminDeleteGameOption,
  adminUpdateGameOption,
  fetchAdminGames,
  type AdminGameOptionOut,
} from "../../api/admin";
import { ApiError } from "../../api/client";
import { useToast } from "../ToastProvider";

export function AdminGamesPanel() {
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const [gameName, setGameName] = useState("");
  const [serverName, setServerName] = useState("");
  const [sortOrder, setSortOrder] = useState("100");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editGame, setEditGame] = useState("");
  const [editServer, setEditServer] = useState("");
  const [editSort, setEditSort] = useState("100");

  const gamesQuery = useQuery({
    queryKey: ["admin-games"],
    queryFn: fetchAdminGames,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["admin-games"] });
    void queryClient.invalidateQueries({ queryKey: ["games"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-audit-logs"] });
  };

  const createMutation = useMutation({
    mutationFn: () =>
      adminCreateGameOption({
        game_name: gameName.trim(),
        server_name: serverName.trim(),
        sort_order: Number(sortOrder) || 100,
        is_active: true,
      }),
    onSuccess: (created) => {
      setGameName("");
      setServerName("");
      setSortOrder("100");
      invalidateAll();
      showToast(`已新增：${created.game_name} · ${created.server_name}`, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "新增失败", "error"),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number;
      payload: Parameters<typeof adminUpdateGameOption>[1];
    }) => adminUpdateGameOption(id, payload),
    onSuccess: () => {
      setEditingId(null);
      invalidateAll();
      showToast("游戏区服配置已更新", "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "更新失败", "error"),
  });

  const deleteMutation = useMutation({
    mutationFn: adminDeleteGameOption,
    onSuccess: (res) => {
      invalidateAll();
      showToast(res.message, "success");
    },
    onError: (err) => showToast(err instanceof ApiError ? err.message : "删除失败", "error"),
  });

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    if (!gameName.trim() || !serverName.trim()) {
      showToast("请填写完整的游戏名称与区服名称", "error");
      return;
    }
    createMutation.mutate();
  };

  const startEdit = (opt: AdminGameOptionOut) => {
    setEditingId(opt.id);
    setEditGame(opt.game_name);
    setEditServer(opt.server_name);
    setEditSort(String(opt.sort_order));
  };

  return (
    <section className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/75 p-5 sm:p-6">
      <div>
        <h2 className="text-sm font-semibold text-white">新增游戏 / 区服字典项</h2>
        <p className="mt-0.5 text-xs text-slate-400">
          已关联历史任务的区服禁止物理删除，请改为“停用”（停用后发单页和大厅筛选不再展示，但历史记录保持完整）。
        </p>
      </div>

      <form onSubmit={handleCreate} className="grid gap-3 border-b border-slate-800 pb-5 sm:grid-cols-12">
        <input
          type="text"
          value={gameName}
          onChange={(e) => setGameName(e.target.value)}
          placeholder="游戏名称（如：CS2）"
          maxLength={64}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-base text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none sm:col-span-4 sm:text-sm"
          required
        />
        <input
          type="text"
          value={serverName}
          onChange={(e) => setServerName(e.target.value)}
          placeholder="区服名称（如：完美平台）"
          maxLength={64}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-base text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none sm:col-span-4 sm:text-sm"
          required
        />
        <input
          type="number"
          min={0}
          max={9999}
          value={sortOrder}
          onChange={(e) => setSortOrder(e.target.value)}
          placeholder="排序"
          className="rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-base text-white focus:border-indigo-500 focus:outline-none sm:col-span-2 sm:text-sm"
        />
        <button
          type="submit"
          disabled={createMutation.isPending}
          className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50 sm:col-span-2"
        >
          {createMutation.isPending ? "添加中…" : "+ 添加"}
        </button>
      </form>

      {gamesQuery.isPending ? (
        <p className="py-8 text-center text-sm text-slate-400">加载游戏区服字典中…</p>
      ) : gamesQuery.isError ? (
        <p className="py-8 text-center text-sm text-rose-300">{gamesQuery.error.message}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="border-b border-slate-800 text-xs text-slate-400">
              <tr>
                <th className="py-2.5 pr-3">排序</th>
                <th className="py-2.5 pr-3">游戏 / 区服</th>
                <th className="py-2.5 pr-3">状态</th>
                <th className="py-2.5 pr-3">关联任务数</th>
                <th className="py-2.5 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {gamesQuery.data.map((opt) => {
                const isEditing = editingId === opt.id;
                return (
                  <tr key={opt.id}>
                    <td className="py-3 pr-3 text-xs text-slate-400">
                      {isEditing ? (
                        <input
                          type="number"
                          min={0}
                          max={9999}
                          value={editSort}
                          onChange={(e) => setEditSort(e.target.value)}
                          className="w-20 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                        />
                      ) : (
                        opt.sort_order
                      )}
                    </td>
                    <td className="py-3 pr-3">
                      {isEditing ? (
                        <div className="flex flex-wrap gap-2">
                          <input
                            type="text"
                            value={editGame}
                            onChange={(e) => setEditGame(e.target.value)}
                            className="w-32 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                          />
                          <input
                            type="text"
                            value={editServer}
                            onChange={(e) => setEditServer(e.target.value)}
                            className="w-32 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-xs text-white"
                          />
                        </div>
                      ) : (
                        <span className="font-medium text-white">
                          {opt.game_name} · <span className="text-indigo-300">{opt.server_name}</span>
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-xs">
                      {opt.is_active ? (
                        <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                          启用中
                        </span>
                      ) : (
                        <span className="rounded-full bg-slate-700/60 px-2 py-0.5 text-slate-400">
                          已停用
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-xs text-slate-300">{opt.task_count} 单</td>
                    <td className="py-3 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-2">
                        {isEditing ? (
                          <>
                            <button
                              type="button"
                              disabled={updateMutation.isPending}
                              onClick={() =>
                                updateMutation.mutate({
                                  id: opt.id,
                                  payload: {
                                    game_name: editGame.trim(),
                                    server_name: editServer.trim(),
                                    sort_order: Number(editSort) || 0,
                                  },
                                })
                              }
                              className="rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500"
                            >
                              保存
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingId(null)}
                              className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
                            >
                              取消
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => startEdit(opt)}
                              className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                            >
                              编辑
                            </button>
                            <button
                              type="button"
                              disabled={updateMutation.isPending}
                              onClick={() =>
                                updateMutation.mutate({
                                  id: opt.id,
                                  payload: { is_active: !opt.is_active },
                                })
                              }
                              className={`rounded-lg border px-2.5 py-1 text-xs ${
                                opt.is_active
                                  ? "border-amber-500/40 text-amber-200 hover:bg-amber-500/10"
                                  : "border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/10"
                              }`}
                            >
                              {opt.is_active ? "停用" : "启用"}
                            </button>
                            <button
                              type="button"
                              disabled={opt.task_count > 0 || deleteMutation.isPending}
                              title={
                                opt.task_count > 0
                                  ? "已有历史任务引用，不可删除，请改用停用"
                                  : "物理删除未使用的字典项"
                              }
                              onClick={() => {
                                if (
                                  window.confirm(
                                    `确认删除「${opt.game_name} · ${opt.server_name}」吗？`
                                  )
                                ) {
                                  deleteMutation.mutate(opt.id);
                                }
                              }}
                              className="rounded-lg border border-rose-500/40 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-500/10 disabled:cursor-not-allowed disabled:opacity-35"
                            >
                              删除
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
