import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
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
import { useJobEvents } from "./hooks/useJobEvents";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DownloadsPage } from "./pages/DownloadsPage";
import { FilesPage } from "./pages/FilesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StoragePage } from "./pages/StoragePage";
import { TelegramPage } from "./pages/TelegramPage";
import { UploadsPage } from "./pages/UploadsPage";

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

  useJobEvents(Boolean(authStatus?.authenticated));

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
            <Route path="/" element={<DashboardPage />} />
            <Route path="/files" element={<FilesPage />} />
            <Route path="/folders" element={<FilesPage foldersOnly />} />
            <Route path="/uploads" element={<UploadsPage />} />
            <Route path="/downloads" element={<DownloadsPage />} />
            <Route path="/storage" element={<StoragePage />} />
            <Route path="/telegram" element={<TelegramPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default App;
