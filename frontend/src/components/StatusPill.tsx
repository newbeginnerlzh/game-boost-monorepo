import type { TaskStatus } from "../api/tasks";

const STATUS_META: Record<TaskStatus, { label: string; className: string }> = {
  OPEN: {
    label: "招募中",
    className: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  },
  IN_PROGRESS: {
    label: "进行中",
    className: "border-sky-500/30 bg-sky-500/15 text-sky-300",
  },
  COMPLETED: {
    label: "已完成",
    className: "border-slate-600/50 bg-slate-700/40 text-slate-300",
  },
  CANCELLED: {
    label: "已取消",
    className: "border-rose-500/30 bg-rose-500/15 text-rose-300",
  },
};

export function StatusPill({ status }: { status: TaskStatus }) {
  const meta = STATUS_META[status];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.className}`}
    >
      {meta.label}
    </span>
  );
}
