import type { MatchedContactOut } from "../../api/matching";
import { useToast } from "../ToastProvider";

interface MatchedContactBoxProps {
  contact: MatchedContactOut;
  posterNickname: string;
  boosterNickname: string | null;
  counterpartyIsBanned: boolean;
}

export function MatchedContactBox({
  contact,
  posterNickname,
  boosterNickname,
  counterpartyIsBanned,
}: MatchedContactBoxProps) {
  const { showToast } = useToast();

  const copyText = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      showToast(`已复制${label}`, "success");
    } catch {
      showToast("复制失败，请手动选中复制", "error");
    }
  };

  return (
    <section className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-emerald-200">已匹配 · 双方联系方式已解锁</h2>
        <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-medium text-emerald-200">
          仅当事双方可见
        </span>
      </div>

      {counterpartyIsBanned && (
        <div className="mt-3 rounded-xl border border-rose-500/50 bg-rose-500/15 px-4 py-3 text-xs leading-relaxed text-rose-200">
          <strong>高风险预警：</strong>
          对方账号当前已被平台封禁，请立即停止进一步交易或账号交接，谨防诈骗！
        </div>
      )}

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-emerald-500/25 bg-slate-950/75 p-4">
          <div className="text-xs text-slate-400">发单人（{posterNickname}）</div>
          <div className="mt-1.5 flex items-center justify-between gap-2">
            <code className="break-all text-sm font-semibold text-white">
              {contact.poster_contact}
            </code>
            <button
              type="button"
              onClick={() => void copyText("发单人联系方式", contact.poster_contact)}
              className="shrink-0 rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-200 transition hover:bg-slate-700"
            >
              复制
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-500/25 bg-slate-950/75 p-4">
          <div className="text-xs text-slate-400">
            中选打手（{boosterNickname ?? "已匹配打手"}）
          </div>
          <div className="mt-1.5 flex items-center justify-between gap-2">
            <code className="break-all text-sm font-semibold text-white">
              {contact.booster_contact}
            </code>
            <button
              type="button"
              onClick={() => void copyText("打手联系方式", contact.booster_contact)}
              className="shrink-0 rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-200 transition hover:bg-slate-700"
            >
              复制
            </button>
          </div>
        </div>
      </div>

      <p className="mt-3 text-xs leading-relaxed text-emerald-100/80">
        安全提醒：请在站外沟通时再次核对任务要求、阶段验收节点与结算方式，切勿使用外挂科技，平台不参与资金担保。
      </p>
    </section>
  );
}
