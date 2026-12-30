import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ColdStartBanner } from "./ColdStartBanner";
import { useToast } from "./ToastProvider";

export function AppLayout() {
  const { user, isLoading, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    showToast("已退出登录", "info");
    navigate("/");
  };

  return (
    <div className="min-h-screen overflow-x-hidden bg-slate-950 text-slate-100">
      <ColdStartBanner />
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2.5 font-bold tracking-tight text-white">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-black text-white shadow-sm shadow-indigo-500/40">
                代
              </span>
              <span className="text-base sm:text-lg">代打撮合站</span>
              <span className="hidden rounded bg-indigo-500/15 px-1.5 py-0.5 text-[11px] font-medium text-indigo-300 sm:inline">
                V1.1 零抽成
              </span>
            </Link>

            <nav className="hidden items-center gap-1 md:flex">
              <NavItem to="/" label="任务大厅" end />
              <NavItem to="/tasks/new" label="发布任务" />
              {user && <NavItem to="/me" label="个人中心" />}
              {user?.role === "ADMIN" && <NavItem to="/admin" label="管理后台" />}
              <NavItem to="/status" label="系统状态" />
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {isLoading ? (
              <span className="text-xs text-slate-400">鉴权中…</span>
            ) : user ? (
              <>
                <Link
                  to="/me"
                  className="hidden items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs transition hover:border-slate-700 sm:flex"
                >
                  <span className="font-medium text-slate-100">{user.nickname}</span>
                  {user.role === "ADMIN" && (
                    <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                      ADMIN
                    </span>
                  )}
                </Link>
                <Link
                  to="/tasks/new"
                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 sm:text-sm"
                >
                  发布任务
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-600 hover:bg-slate-800 sm:text-sm"
                >
                  退出
                </button>
              </>
            ) : (
              <Link
                to="/auth"
                className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 sm:text-sm"
              >
                登录 / 注册
              </Link>
            )}
          </div>
        </div>

        {/* Mobile quick nav */}
        <nav className="flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 px-4 py-2 md:hidden">
          <NavItem to="/" label="任务大厅" end />
          <NavItem to="/tasks/new" label="发布任务" />
          {user && <NavItem to="/me" label="个人中心" />}
          {user?.role === "ADMIN" && <NavItem to="/admin" label="管理后台" />}
          <NavItem to="/status" label="系统状态" />
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
    </div>
  );
}

function NavItem({ to, label, end }: { to: string; label: string; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        `rounded-lg px-3 py-1.5 text-sm font-medium transition ${
          isActive
            ? "bg-slate-800 text-white"
            : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
        }`
      }
    >
      {label}
    </NavLink>
  );
}
