import { useQuery } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  fetchGameOptions,
  fetchTasks,
  type TaskPublicOut,
  type TaskStatus,
} from "../api/tasks";
import { StatusPill } from "../components/StatusPill";
import { useAuth } from "../context/AuthContext";

const STATUS_FILTERS: Array<{ value: TaskStatus | ""; label: string }> = [
  { value: "", label: "全部状态" },
  { value: "OPEN", label: "招募中" },
  { value: "IN_PROGRESS", label: "进行中" },
  { value: "COMPLETED", label: "已完成" },
];

const PAGE_SIZE = 12;

function formatUtcTimestamp(raw: string): string {
  const normalized = /[zZ]|[+-]\d{2}:\d{2}$/.test(raw) ? raw : `${raw}Z`;
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) {
    return raw;
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function HallPage() {
  const { user } = useAuth();
  const [selectedGame, setSelectedGame] = useState("");
  const [selectedOptionId, setSelectedOptionId] = useState<number | undefined>(undefined);
  const [selectedStatus, setSelectedStatus] = useState<TaskStatus | "">("OPEN");
  const [keywordInput, setKeywordInput] = useState("");
  const [appliedKeyword, setAppliedKeyword] = useState("");
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [page, setPage] = useState(1);

  const activeFilterCount =
    (selectedGame ? 1 : 0) + (selectedOptionId ? 1 : 0) + (appliedKeyword ? 1 : 0);

  const gamesQuery = useQuery({
    queryKey: ["games"],
    queryFn: fetchGameOptions,
    staleTime: 5 * 60_000,
  });

  const uniqueGameNames = useMemo(() => {
    const names = new Set<string>();
    for (const opt of gamesQuery.data ?? []) {
      names.add(opt.game_name);
    }
    return Array.from(names);
  }, [gamesQuery.data]);

  const serversForSelectedGame = useMemo(() => {
    if (!selectedGame) return [];
    return (gamesQuery.data ?? []).filter((opt) => opt.game_name === selectedGame);
  }, [gamesQuery.data, selectedGame]);

  const tasksQuery = useQuery({
    queryKey: [
      "tasks",
      {
        game_name: selectedGame || undefined,
        game_option_id: selectedOptionId,
        status: selectedStatus || undefined,
        keyword: appliedKeyword || undefined,
        page,
      },
    ],
    queryFn: () =>
      fetchTasks({
        game_name: selectedGame || undefined,
        game_option_id: selectedOptionId,
        status: selectedStatus || undefined,
        keyword: appliedKeyword || undefined,
        page,
        page_size: PAGE_SIZE,
      }),
  });

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    setAppliedKeyword(keywordInput.trim());
    setPage(1);
  };

  const resetFilters = () => {
    setSelectedGame("");
    setSelectedOptionId(undefined);
    setSelectedStatus("OPEN");
    setKeywordInput("");
    setAppliedKeyword("");
    setPage(1);
  };

  const total = tasksQuery.data?.meta.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-6">
      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950/50 p-6 sm:flex-row sm:items-center">
        <div>
          <span className="inline-flex items-center rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
            纯免费 · 零抽成 · 联系方式动态脱敏
          </span>
          <h1 className="mt-2.5 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            任务撮合大厅
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            公开列表绝不暴露微信号/QQ，仅在发单人选定打手后向当事双方解锁。
          </p>
        </div>

        <Link
          to="/tasks/new"
          className="inline-flex shrink-0 items-center justify-center rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition hover:bg-indigo-500"
        >
          + 发布代打任务
        </Link>
      </section>

      {/* Filter Bar (collapsible on mobile to keep task cards above the fold) */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 sm:p-5">
        <div className="flex items-center justify-between gap-2 md:hidden">
          <button
            type="button"
            onClick={() => setMobileFiltersOpen((v) => !v)}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-xs font-medium text-slate-200"
          >
            <span>{mobileFiltersOpen ? "收起筛选" : "筛选游戏 / 区服 / 关键词"}</span>
            {activeFilterCount > 0 && (
              <span className="rounded-full bg-indigo-600 px-1.5 py-0.5 text-[10px] text-white">
                {activeFilterCount}
              </span>
            )}
          </button>
          <span className="text-xs text-slate-400">共 {total} 条</span>
        </div>

        <form
          onSubmit={handleSearchSubmit}
          className={`${mobileFiltersOpen ? "mt-3 grid" : "hidden"} gap-3 md:mt-0 md:grid md:grid-cols-12`}
        >
          <select
            aria-label="筛选游戏"
            value={selectedGame}
            onChange={(e) => {
              setSelectedGame(e.target.value);
              setSelectedOptionId(undefined);
              setPage(1);
            }}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-base text-slate-100 focus:border-indigo-500 focus:outline-none sm:text-sm md:col-span-3"
          >
            <option value="">全部游戏</option>
            {uniqueGameNames.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>

          <select
            aria-label="筛选区服"
            value={selectedOptionId ?? ""}
            disabled={!selectedGame}
            onChange={(e) => {
              setSelectedOptionId(e.target.value ? Number(e.target.value) : undefined);
              setPage(1);
            }}
            className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2.5 text-base text-slate-100 focus:border-indigo-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50 sm:text-sm md:col-span-3"
          >
            <option value="">{selectedGame ? "全部区服" : "请先选择游戏"}</option>
            {serversForSelectedGame.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.server_name}
              </option>
            ))}
          </select>

          <div className="flex gap-2 md:col-span-6">
            <input
              type="search"
              value={keywordInput}
              onChange={(e) => setKeywordInput(e.target.value)}
              placeholder="搜索标题或任务要求关键词…"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-base text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none sm:text-sm"
            />
            <button
              type="submit"
              className="shrink-0 rounded-xl bg-slate-800 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-slate-700"
            >
              搜索
            </button>
          </div>
        </form>

        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {STATUS_FILTERS.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => {
                  setSelectedStatus(item.value);
                  setPage(1);
                }}
                className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                  selectedStatus === item.value
                    ? "bg-indigo-600 text-white"
                    : "bg-slate-800/80 text-slate-300 hover:bg-slate-800"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-3 text-xs text-slate-400">
            <span>共 {total} 条任务</span>
            <button
              type="button"
              onClick={resetFilters}
              className="text-indigo-400 transition hover:text-indigo-300"
            >
              重置筛选
            </button>
          </div>
        </div>
      </section>

      {/* Task Cards */}
      {tasksQuery.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-48 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            />
          ))}
        </div>
      ) : tasksQuery.isError ? (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center">
          <p className="text-sm text-rose-200">{tasksQuery.error.message}</p>
          <button
            type="button"
            onClick={() => void tasksQuery.refetch()}
            className="mt-3 rounded-lg bg-slate-800 px-4 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
          >
            重试加载
          </button>
        </div>
      ) : tasksQuery.data.items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-14 text-center">
          <p className="text-base font-medium text-slate-200">当前筛选条件下暂无任务</p>
          <p className="mt-1 text-sm text-slate-500">
            可以尝试放宽筛选条件，或成为第一个发布任务的玩家。
          </p>
          <div className="mt-5 flex justify-center gap-3">
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
            >
              清空筛选
            </button>
            <Link
              to="/tasks/new"
              className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
            >
              发布任务
            </Link>
          </div>
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {tasksQuery.data.items.map((task) => (
              <TaskCard key={task.id} task={task} currentUserId={user?.id ?? null} />
            ))}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-slate-700 px-3.5 py-1.5 text-sm text-slate-200 transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                上一页
              </button>
              <span className="text-sm text-slate-400">
                第 {page} / {totalPages} 页
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-slate-700 px-3.5 py-1.5 text-sm text-slate-200 transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                下一页
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function TaskCard({
  task,
  currentUserId,
}: {
  task: TaskPublicOut;
  currentUserId: number | null;
}) {
  const canEdit = currentUserId === task.poster_id && task.status === "OPEN";

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/75 p-5 transition hover:border-slate-700">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="rounded-md bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
            {task.game_name} · {task.server_name}
          </span>
          <div className="flex items-center gap-1.5">
            {task.reopen_count > 0 && (
              <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-300">
                重开 {task.reopen_count} 次
              </span>
            )}
            <StatusPill status={task.status} />
          </div>
        </div>

        <Link
          to={`/tasks/${task.id}`}
          className="mt-3 block text-base font-semibold text-white transition hover:text-indigo-300"
        >
          {task.title}
        </Link>

        <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-400">
          {task.description}
        </p>
      </div>

      <div className="mt-5 space-y-3 border-t border-slate-800/80 pt-3.5">
        <div className="flex items-center justify-between gap-2 text-sm">
          <span className="text-xs text-slate-500">参考报酬</span>
          <span className="font-semibold text-amber-300">{task.reward_note}</span>
        </div>

        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>
            发单：
            <Link
              to={`/users/${task.poster_id}`}
              className="text-slate-300 transition hover:text-indigo-300 hover:underline"
            >
              {task.poster_nickname}
            </Link>
          </span>
          <span>{formatUtcTimestamp(task.created_at)}</span>
        </div>

        <div className="flex items-center gap-2 pt-1">
          <Link
            to={`/tasks/${task.id}`}
            className="flex-1 rounded-xl bg-slate-800 py-2 text-center text-xs font-medium text-slate-100 transition hover:bg-slate-700"
          >
            查看详情
          </Link>
          {canEdit && (
            <Link
              to={`/tasks/${task.id}/edit`}
              className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-3 py-2 text-xs font-medium text-indigo-300 transition hover:bg-indigo-500/20"
            >
              编辑
            </Link>
          )}
        </div>
      </div>
    </article>
  );
}
