import type { ApplicationCloseReason, ApplicationStatus } from "../api/matching";

const APP_STATUS_META: Record<ApplicationStatus, { label: string; className: string }> = {
  PENDING: {
    label: "待发单人选定",
    className: "border-amber-500/30 bg-amber-500/15 text-amber-300",
  },
  ACCEPTED: {
    label: "已中选",
    className: "border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
  },
  REJECTED: {
    label: "未中选 / 已关闭",
    className: "border-slate-600/50 bg-slate-700/40 text-slate-300",
  },
  WITHDRAWN: {
    label: "已撤回",
    className: "border-slate-700 bg-slate-800/70 text-slate-400",
  },
};

const CLOSE_REASON_LABELS: Record<ApplicationCloseReason, string> = {
  POSTER_REJECTED: "发单人拒绝",
  OTHER_SELECTED: "发单人已选定其他打手",
  TASK_CANCELLED: "任务已取消",
  TASK_REOPENED: "发单人重开任务",
  ADMIN_REMOVED: "任务被管理员下架",
  USER_BANNED: "账号封禁联动关闭",
};

export function ApplicationStatusPill({
  status,
  closeReason,
}: {
  status: ApplicationStatus;
  closeReason?: ApplicationCloseReason | null;
}) {
  const meta = APP_STATUS_META[status];
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span
        className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.className}`}
      >
        {meta.label}
      </span>
      {closeReason && (
        <span className="text-xs text-slate-500">({CLOSE_REASON_LABELS[closeReason]})</span>
      )}
    </span>
  );
}
