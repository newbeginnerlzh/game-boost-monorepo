import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { ApiError } from "../../api/client";
import { createTaskReview, type ReviewRating } from "../../api/reviews";
import { useToast } from "../ToastProvider";

interface ReviewModalProps {
  taskId: number;
  counterpartyNickname: string;
  onClose: () => void;
}

export function ReviewModal({ taskId, counterpartyNickname, onClose }: ReviewModalProps) {
  const queryClient = useQueryClient();
  const { showToast } = useToast();
  const [rating, setRating] = useState<ReviewRating>("GOOD");
  const [comment, setComment] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () => createTaskReview(taskId, { rating, comment: comment.trim() }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["task", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["user-profile"] });
      void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
      showToast("评价已提交，感谢共建透明信用环境！", "success");
      onClose();
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "提交评价失败";
      setErrorMsg(msg);
      showToast(msg, "error");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    mutation.mutate();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-white">提交双向互评</h3>
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-slate-400 hover:text-slate-200"
          >
            关闭
          </button>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          评价对象：<strong className="text-slate-200">{counterpartyNickname}</strong>（每人每单仅限评价 1 次，提交后不可更改）
        </p>

        {errorMsg && (
          <div className="mt-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setRating("GOOD")}
              className={`rounded-xl border py-3 text-sm font-semibold transition ${
                rating === "GOOD"
                  ? "border-emerald-500 bg-emerald-500/20 text-emerald-200"
                  : "border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600"
              }`}
            >
              👍 好评
            </button>
            <button
              type="button"
              onClick={() => setRating("BAD")}
              className={`rounded-xl border py-3 text-sm font-semibold transition ${
                rating === "BAD"
                  ? "border-rose-500 bg-rose-500/20 text-rose-200"
                  : "border-slate-700 bg-slate-950 text-slate-400 hover:border-slate-600"
              }`}
            >
              👎 差评
            </button>
          </div>

          <div>
            <label htmlFor="review-comment" className="mb-1.5 block text-xs font-medium text-slate-300">
              补充评语（可选，最多 500 字，禁止夹带联系方式）
            </label>
            <textarea
              id="review-comment"
              rows={4}
              maxLength={500}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="客观描述本次合作体验（例如：沟通顺畅、纯手打效率高、结算爽快等）"
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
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
              className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50 sm:py-2"
            >
              {mutation.isPending ? "提交中…" : "确认提交评价"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
