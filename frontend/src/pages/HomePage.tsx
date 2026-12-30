import { useQuery } from "@tanstack/react-query";
import { API_BASE_URL } from "../api/client";
import { fetchContractsSnapshot, fetchHealthz, fetchReadyz } from "../api/health";

export function HomePage() {
  const healthQuery = useQuery({
    queryKey: ["healthz"],
    queryFn: fetchHealthz,
    retry: 1,
  });

  const readyQuery = useQuery({
    queryKey: ["readyz"],
    queryFn: fetchReadyz,
    retry: 0,
  });

  const contractsQuery = useQuery({
    queryKey: ["contracts"],
    queryFn: fetchContractsSnapshot,
    retry: 1,
  });

  const refreshAll = () => {
    void healthQuery.refetch();
    void readyQuery.refetch();
    void contractsQuery.refetch();
  };

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-6 px-4 py-10 sm:px-6">
      <header className="flex flex-col justify-between gap-4 border-b border-slate-800 pb-6 sm:flex-row sm:items-center">
        <div>
          <span className="inline-flex items-center rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            Slice 0 · Walking Skeleton
          </span>
          <h1 className="mt-3 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            游戏代打撮合平台 V1.1
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            后端地址：<code className="text-slate-200">{API_BASE_URL}</code>
          </p>
        </div>

        <button
          type="button"
          onClick={refreshAll}
          className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500"
        >
          重新探测连通性
        </button>
      </header>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">API 存活探针 (/healthz)</h2>
            <StatusBadge
              isLoading={healthQuery.isPending}
              isOk={healthQuery.isSuccess && healthQuery.data.status === "ok"}
            />
          </div>
          {healthQuery.isSuccess ? (
            <dl className="mt-4 space-y-1 text-sm text-slate-300">
              <div className="flex justify-between">
                <dt className="text-slate-400">应用名</dt>
                <dd>{healthQuery.data.app_name}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">环境</dt>
                <dd>{healthQuery.data.env}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">版本</dt>
                <dd>{healthQuery.data.version}</dd>
              </div>
            </dl>
          ) : healthQuery.isError ? (
            <p className="mt-3 text-sm text-rose-400">{healthQuery.error.message}</p>
          ) : (
            <p className="mt-3 text-sm text-slate-400">探测中…</p>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">MySQL 8.0 就绪探针 (/readyz)</h2>
            <StatusBadge
              isLoading={readyQuery.isPending}
              isOk={readyQuery.isSuccess && readyQuery.data.database === "ok"}
            />
          </div>
          {readyQuery.isSuccess ? (
            <dl className="mt-4 space-y-1 text-sm text-slate-300">
              <div className="flex justify-between">
                <dt className="text-slate-400">就绪态</dt>
                <dd>{readyQuery.data.status}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">数据库方言</dt>
                <dd>{readyQuery.data.database_dialect}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">连通性</dt>
                <dd className="text-emerald-400">{readyQuery.data.database}</dd>
              </div>
            </dl>
          ) : readyQuery.isError ? (
            <p className="mt-3 text-sm text-rose-400">{readyQuery.error.message}</p>
          ) : (
            <p className="mt-3 text-sm text-slate-400">探测中…</p>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200">
            已冻结前后端共享契约 (/api/v1/meta/contracts)
          </h2>
          {contractsQuery.isSuccess && (
            <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
              {contractsQuery.data.api_version}
            </span>
          )}
        </div>

        {contractsQuery.isSuccess ? (
          <div className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                任务业务状态
              </h3>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {contractsQuery.data.task_statuses.map((st) => (
                  <span
                    key={st}
                    className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-xs text-slate-200"
                  >
                    {st}
                  </span>
                ))}
              </div>
            </div>
            <div>
              <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                风控可见性（正交）
              </h3>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {contractsQuery.data.task_visibilities.map((vis) => (
                  <span
                    key={vis}
                    className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-xs text-slate-200"
                  >
                    {vis}
                  </span>
                ))}
              </div>
            </div>
            <div>
              <h3 className="text-xs font-medium uppercase tracking-wider text-slate-400">
                核心不变式阈值
              </h3>
              <ul className="mt-2 space-y-1 text-xs text-slate-300">
                <li>单任务最多重开：{contractsQuery.data.max_task_reopen_count} 次</li>
                <li>自动折叠举报人数：{contractsQuery.data.auto_hide_report_threshold} 人</li>
                <li>有效举报账号账龄：≥ {contractsQuery.data.report_account_min_age_hours} 小时</li>
              </ul>
            </div>
          </div>
        ) : contractsQuery.isError ? (
          <p className="mt-3 text-sm text-rose-400">{contractsQuery.error.message}</p>
        ) : (
          <p className="mt-3 text-sm text-slate-400">加载契约快照中…</p>
        )}
      </section>
    </main>
  );
}

function StatusBadge({ isLoading, isOk }: { isLoading: boolean; isOk: boolean }) {
  if (isLoading) {
    return (
      <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
        检查中
      </span>
    );
  }
  return isOk ? (
    <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
      正常
    </span>
  ) : (
    <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-xs font-medium text-rose-300">
      异常 / 未启动
    </span>
  );
}
