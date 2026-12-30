import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  createTask,
  fetchGameOptions,
  fetchTaskEditDraft,
  updateTask,
  type GameOptionOut,
  type TaskEditDraftOut,
} from "../api/tasks";
import { useToast } from "../components/ToastProvider";
import { useAuth } from "../context/AuthContext";

export function TaskFormPage() {
  const { id } = useParams();
  const isEditMode = Boolean(id);
  const taskId = id ? Number(id) : null;
  const location = useLocation();
  const { isAuthenticated, isLoading } = useAuth();

  const gamesQuery = useQuery({
    queryKey: ["games"],
    queryFn: fetchGameOptions,
    staleTime: 5 * 60_000,
  });

  const draftQuery = useQuery({
    queryKey: ["task-edit-draft", taskId],
    queryFn: () => fetchTaskEditDraft(taskId!),
    enabled: isEditMode && Boolean(taskId) && isAuthenticated,
    retry: false,
  });

  if (isLoading) {
    return <p className="py-12 text-center text-sm text-slate-400">校验登录状态中…</p>;
  }

  if (!isAuthenticated) {
    return <Navigate to={`/auth?redirect=${encodeURIComponent(location.pathname)}`} replace />;
  }

  if (gamesQuery.isPending || (isEditMode && draftQuery.isPending)) {
    return <p className="py-12 text-center text-sm text-slate-400">加载表单数据中…</p>;
  }

  if (gamesQuery.isError) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-sm text-rose-200">
        无法加载游戏区服字典：{gamesQuery.error.message}
      </div>
    );
  }

  if (isEditMode && draftQuery.isError) {
    return (
      <div className="mx-auto max-w-2xl rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6">
        <p className="text-sm text-rose-200">{draftQuery.error.message}</p>
        <Link
          to="/"
          className="mt-4 inline-block rounded-lg bg-slate-800 px-4 py-2 text-xs font-medium text-white hover:bg-slate-700"
        >
          返回任务大厅
        </Link>
      </div>
    );
  }

  const formKey = isEditMode && draftQuery.data ? `edit-${draftQuery.data.id}` : "create";
  return (
    <TaskFormInner
      key={formKey}
      games={gamesQuery.data}
      draft={isEditMode ? (draftQuery.data ?? null) : null}
    />
  );
}

function TaskFormInner({
  games,
  draft,
}: {
  games: GameOptionOut[];
  draft: TaskEditDraftOut | null;
}) {
  const isEditMode = Boolean(draft);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const initialOption = draft
    ? games.find((g) => g.id === draft.game_option_id) ?? games[0]
    : games[0];

  const [selectedGame, setSelectedGame] = useState(initialOption?.game_name ?? "");
  const [gameOptionId, setGameOptionId] = useState<number>(initialOption?.id ?? 0);
  const [title, setTitle] = useState(draft?.title ?? "");
  const [description, setDescription] = useState(draft?.description ?? "");
  const [rewardNote, setRewardNote] = useState(draft?.reward_note ?? "");
  const [posterContact, setPosterContact] = useState(draft?.poster_contact ?? "");
  const [acceptedDisclaimer, setAcceptedDisclaimer] = useState(isEditMode);
  const [formError, setFormError] = useState<string | null>(null);

  const uniqueGameNames = useMemo(() => {
    const names = new Set<string>();
    for (const g of games) names.add(g.game_name);
    return Array.from(names);
  }, [games]);

  const serversForGame = useMemo(
    () => games.filter((g) => g.game_name === selectedGame),
    [games, selectedGame]
  );

  const createMutation = useMutation({
    mutationFn: createTask,
    onSuccess: (created) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      showToast("任务发布成功，已上架至大厅", "success");
      navigate(`/tasks/${created.id}`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "发布失败，请检查表单内容";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  const updateMutation = useMutation({
    mutationFn: (payload: Parameters<typeof updateTask>[1]) => updateTask(draft!.id, payload),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", updated.id] });
      void queryClient.invalidateQueries({ queryKey: ["task-edit-draft", updated.id] });
      showToast("任务修改已保存", "success");
      navigate(`/tasks/${updated.id}`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "保存修改失败";
      setFormError(msg);
      showToast(msg, "error");
    },
  });

  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const handleGameChange = (nextGame: string) => {
    setSelectedGame(nextGame);
    const firstServer = games.find((g) => g.game_name === nextGame);
    setGameOptionId(firstServer?.id ?? 0);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!gameOptionId) {
      setFormError("请选择有效的游戏与区服");
      return;
    }
    if (title.trim().length < 4) {
      setFormError("任务标题至少需要 4 个字符");
      return;
    }
    if (description.trim().length < 10) {
      setFormError("任务详情描述至少需要 10 个字符");
      return;
    }
    if (!rewardNote.trim()) {
      setFormError("请填写参考报酬说明");
      return;
    }
    if (posterContact.trim().length < 3) {
      setFormError("请填写有效的联系方式（至少 3 个字符）");
      return;
    }

    if (isEditMode) {
      updateMutation.mutate({
        game_option_id: gameOptionId,
        title: title.trim(),
        description: description.trim(),
        reward_note: rewardNote.trim(),
        poster_contact: posterContact.trim(),
      });
      return;
    }

    if (!acceptedDisclaimer) {
      setFormError("发单前请先阅读并勾选免责与防诈骗告知");
      return;
    }

    createMutation.mutate({
      game_option_id: gameOptionId,
      title: title.trim(),
      description: description.trim(),
      reward_note: rewardNote.trim(),
      poster_contact: posterContact.trim(),
      accepted_disclaimer: true,
    });
  };

  return (
    <div className="mx-auto max-w-2xl">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 sm:p-8">
        <div className="mb-6 flex items-center justify-between border-b border-slate-800 pb-4">
          <div>
            <h1 className="text-xl font-bold text-white sm:text-2xl">
              {isEditMode ? "编辑代打任务" : "发布新任务"}
            </h1>
            <p className="mt-1 text-xs text-slate-400">
              {isEditMode
                ? "仅“招募中”状态允许修改，选定打手后核心需求与报酬将被锁定。"
                : "请勿在标题或描述中留下微信号、QQ 或手机号，系统会自动拦截。"}
            </p>
          </div>
          <Link to="/" className="text-xs text-slate-400 hover:text-slate-200">
            返回大厅
          </Link>
        </div>

        {formError && (
          <div className="mb-5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="task-game" className="mb-1.5 block text-sm font-medium text-slate-200">
                游戏
              </label>
              <select
                id="task-game"
                value={selectedGame}
                onChange={(e) => handleGameChange(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {uniqueGameNames.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="task-server"
                className="mb-1.5 block text-sm font-medium text-slate-200"
              >
                区服
              </label>
              <select
                id="task-server"
                value={gameOptionId}
                onChange={(e) => setGameOptionId(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                {serversForGame.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.server_name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label htmlFor="task-title" className="mb-1.5 block text-sm font-medium text-slate-200">
              任务标题（4~120 字）
            </label>
            <input
              id="task-title"
              type="text"
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="例如：王者荣耀巅峰赛 1800 冲 2000，纯手打"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <div>
            <label htmlFor="task-desc" className="mb-1.5 block text-sm font-medium text-slate-200">
              任务详细要求（10~3000 字）
            </label>
            <textarea
              id="task-desc"
              rows={5}
              maxLength={3000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="写明当前段位、目标段位、可上号时间段、英雄池/胜率要求等（禁止写联系方式）"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <div>
            <label
              htmlFor="task-reward"
              className="mb-1.5 block text-sm font-medium text-slate-200"
            >
              参考报酬说明
            </label>
            <input
              id="task-reward"
              type="text"
              maxLength={120}
              value={rewardNote}
              onChange={(e) => setRewardNote(e.target.value)}
              placeholder="例如：50元/100分，或 200元打包（线下自行结算）"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
          </div>

          <div className="rounded-xl border border-indigo-500/30 bg-indigo-500/5 p-4">
            <label
              htmlFor="task-contact"
              className="mb-1.5 block text-sm font-medium text-indigo-200"
            >
              你的私密联系方式（脱敏存储）
            </label>
            <input
              id="task-contact"
              type="text"
              maxLength={120}
              value={posterContact}
              onChange={(e) => setPosterContact(e.target.value)}
              placeholder="例如：微信 xxx 或 QQ xxx（仅选定打手后对该打手可见）"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              required
            />
            <p className="mt-1.5 text-xs text-slate-400">
              大厅列表、游客及未中选申请者均无法获取此字段，仅在你主动选定打手后解锁。
            </p>
          </div>

          {!isEditMode && (
            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs leading-relaxed text-amber-100">
              <input
                type="checkbox"
                checked={acceptedDisclaimer}
                onChange={(e) => setAcceptedDisclaimer(e.target.checked)}
                className="mt-0.5 h-4 w-4 shrink-0 rounded border-amber-400 accent-indigo-600"
              />
              <span>
                我已充分知晓并同意：本平台仅提供<strong>纯免费信息撮合</strong>，不提供资金担保或押金托管；
                代打涉及账号共享与线下结算风险，请自行核实对方信用记录，切勿轻信提前转账、验证码登录或使用外挂科技，风险自行承担。
              </span>
            </label>
          )}

          <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:items-center sm:justify-end">
            <Link
              to="/"
              className="rounded-xl border border-slate-700 px-4 py-2.5 text-center text-sm text-slate-300 hover:bg-slate-800"
            >
              取消
            </Link>
            <button
              type="submit"
              disabled={isSubmitting}
              className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? "提交中…" : isEditMode ? "保存修改" : "确认发布"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
