import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  DownloadCloud,
  Files,
  FolderOpen,
  HardDrive,
  LayoutDashboard,
  LogOut,
  Moon,
  Send,
  Settings,
  Sun,
  UploadCloud,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { fetchAuthStatus, logoutOwner } from "./api/auth";
import { fetchHealth } from "./api/health";
import { AuthPage } from "./pages/AuthPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TelegramPage } from "./pages/TelegramPage";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/files", label: "My Files", icon: Files },
  { to: "/folders", label: "Folders", icon: FolderOpen },
  { to: "/uploads", label: "Upload Queue", icon: UploadCloud },
  { to: "/downloads", label: "Download Queue", icon: DownloadCloud },
  { to: "/storage", label: "Storage Overview", icon: HardDrive },
  { to: "/telegram", label: "Telegram Connection", icon: Send },
  { to: "/settings", label: "Settings", icon: Settings },
];

function StatusBadge({ label, ok }: { label: string; ok: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
        ok
          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
          : "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-emerald-500" : "bg-amber-500"}`} />
      {label}
    </span>
  );
}

function DashboardPlaceholder() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: 1,
    refetchInterval: 30_000,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Platform authentication and database are active. Telegram linking and file storage arrive in Phases 3–7.
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <Activity className="h-5 w-5 text-sky-600 dark:text-sky-400" />
            <h2 className="text-base font-medium">Backend Service Health</h2>
          </div>
          {isLoading && <span className="text-xs text-slate-500">Checking...</span>}
          {isError && <StatusBadge label="Unreachable" ok={false} />}
          {data && <StatusBadge label={data.status === "ok" ? "Operational" : "Degraded"} ok={data.status === "ok"} />}
        </div>

        <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">API</dt>
            <dd className="mt-1 text-sm font-semibold">{data ? data.environment : isError ? "offline" : "—"}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">PostgreSQL</dt>
            <dd className="mt-1 text-sm font-semibold">{data ? data.database : isError ? "unavailable" : "—"}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Redis</dt>
            <dd className="mt-1 text-sm font-semibold">{data ? data.redis : isError ? "unavailable" : "—"}</dd>
          </div>
        </dl>
      </div>
    </div>
  );
}

function SectionPlaceholder({ title, phaseNote }: { title: string; phaseNote: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white/70 p-8 text-center dark:border-slate-700 dark:bg-slate-900/60">
      <h1 className="text-xl font-semibold">{title}</h1>
      <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">{phaseNote}</p>
    </div>
  );
}

export function App() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const [dark, setDark] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const { data: authStatus, isLoading: authLoading, isError: authError } = useQuery({
    queryKey: ["auth-status"],
    queryFn: fetchAuthStatus,
    retry: false,
  });

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading Telegram Drive...
      </div>
    );
  }

  if (authError || !authStatus) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-center">
        <div className="max-w-md rounded-xl border border-amber-200 bg-amber-50 p-6 dark:border-amber-900/60 dark:bg-amber-950/30">
          <h1 className="text-base font-semibold text-amber-900 dark:text-amber-200">Backend Unreachable</h1>
          <p className="mt-1 text-sm text-amber-800 dark:text-amber-300">
            Could not check authentication status. Confirm the API service is running.
          </p>
        </div>
      </div>
    );
  }

  if (!authStatus.initialized) {
    return <AuthPage mode="setup" onSuccess={() => queryClient.invalidateQueries({ queryKey: ["auth-status"] })} />;
  }

  if (!authStatus.authenticated) {
    return <AuthPage mode="login" onSuccess={() => queryClient.invalidateQueries({ queryKey: ["auth-status"] })} />;
  }

  async function handleLogout() {
    await logoutOwner();
    queryClient.clear();
    queryClient.invalidateQueries({ queryKey: ["auth-status"] });
  }

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex w-full flex-col border-b border-slate-200 bg-white md:w-64 md:border-b-0 md:border-r dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between px-4 py-4">
          <div className="flex items-center gap-2 font-semibold tracking-tight">
            <HardDrive className="h-5 w-5 text-sky-600 dark:text-sky-400" />
            <span>Telegram Drive</span>
          </div>
          <button
            type="button"
            onClick={() => setDark((prev) => !prev)}
            aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
        <nav className="flex flex-1 gap-1 overflow-x-auto px-2 pb-3 md:flex-col md:pb-4" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
            const active = location.pathname === to;
            return (
              <Link
                key={to}
                to={to}
                className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300"
                    : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
        <div className="hidden border-t border-slate-200 p-3 md:block dark:border-slate-800">
          <div className="mb-2 truncate px-2 text-xs text-slate-500">{authStatus.user?.email}</div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <LogOut className="h-4 w-4" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8">
        <div className="mx-auto max-w-5xl">
          <Routes>
            <Route path="/" element={<DashboardPlaceholder />} />
            <Route path="/files" element={<SectionPlaceholder title="My Files" phaseNote="Implemented in Phase 7." />} />
            <Route path="/folders" element={<SectionPlaceholder title="Folders" phaseNote="Implemented in Phase 7." />} />
            <Route path="/uploads" element={<SectionPlaceholder title="Upload Queue" phaseNote="Implemented in Phase 5 & 8." />} />
            <Route path="/downloads" element={<SectionPlaceholder title="Download Queue" phaseNote="Implemented in Phase 7 & 8." />} />
            <Route path="/storage" element={<SectionPlaceholder title="Storage Overview" phaseNote="Implemented in Phase 7." />} />
            <Route path="/telegram" element={<TelegramPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default App;
