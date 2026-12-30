import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { reportTask } from "../../api/reviews";
import { useToast } from "../ToastProvider";

const PRESET_REASONS = [
  "疑似骗子 / 诱导先款或骗取账号密码",
  "包含外挂 / 科技脚本等违规代打内容",
  "恶意广告 / 导流拉人或虚假刷单任务",
  "发单人恶意逃单 / 选人后反悔扯皮",
];

interface ReportModalProps {
  taskId: number;
  onClose: () => void;
}

export function ReportModal({ taskId, onClose }: ReportModalProps) {
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const [reason, setReason] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () => reportTask(taskId, { reason: reason.trim() }),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      showToast(
        res.auto_hidden_triggered
          ? "举报已受理，该任务已触发自动折叠并转入管理员核查"
          : "举报已提交，感谢协助维护社区安全",
        "success"
      );
      onClose();
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "提交举报失败";
      setErrorMsg(msg);
      showToast(msg, "error");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    if (reason.trim().length < 5) {
      setErrorMsg("请至少填写 5 个字符的举报理由");
      return;
    }
    mutation.mutate();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-white">举报违规任务</h3>
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-slate-400 hover:text-slate-200"
          >
            关闭
          </button>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          为防恶意炸单，注册满 24 小时的有效账号累计 3 人举报后自动折叠待审。恶意滥用举报将被封禁。
        </p>

        {errorMsg && (
          <div className="mt-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
            {errorMsg}
          </div>
        )}

        <div className="mt-4 flex flex-wrap gap-1.5">
          {PRESET_REASONS.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => setReason(preset)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300 transition hover:border-rose-500/50 hover:text-rose-200"
            >
              {preset}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label htmlFor="report-reason" className="mb-1.5 block text-xs font-medium text-slate-300">
              具体举报说明（5~500 字）
            </label>
            <textarea
              id="report-reason"
              rows={4}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="请简要说明该任务存在的违规、诈骗或虚假信息情况…"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
              required
            />
          </div>

          <div className="flex flex-col-reverse gap-2.5 pt-1 sm:flex-row sm:justify-end">
            <button
              type="button"
              disabled={mutation.isPending}
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-4 py-2.5 text-xs font-medium text-slate-300 hover:bg-slate-800 sm:py-2"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-xl bg-rose-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50 sm:py-2"
            >
              {mutation.isPending ? "提交中…" : "确认提交举报"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
