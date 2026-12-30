import { useEffect, useState } from "react";
import { subscribeSlowRequests } from "../api/client";

export function ColdStartBanner() {
  const [slowCount, setSlowCount] = useState(0);

  useEffect(() => {
    return subscribeSlowRequests(setSlowCount);
  }, []);

  if (slowCount === 0) {
    return null;
  }

  return (
    <div
      role="status"
      className="border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-center text-sm text-amber-200"
    >
      正在连接或唤醒后端服务（免费实例冷启动可能需要 30~60 秒），请稍候…
    </div>
  );
}
