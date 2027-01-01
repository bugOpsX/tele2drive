import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  DownloadCloud,
  Files,
  FolderOpen,
  HardDrive,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Send,
  Settings,
  Sun,
  UploadCloud,
  X,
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

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/files", label: "My Files", icon: Files },
      { to: "/folders", label: "Folders", icon: FolderOpen },
    ],
  },
  {
    label: "Transfers",
    items: [
      { to: "/uploads", label: "Upload Queue", icon: UploadCloud },
      { to: "/downloads", label: "Download Queue", icon: DownloadCloud },
    ],
  },
  {
    label: "System",
    items: [
      { to: "/storage", label: "Storage Overview", icon: HardDrive },
      { to: "/telegram", label: "Telegram Connection", icon: Send },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

function getInitials(email?: string): string {
  if (!email) return "TD";
  const part = email.split("@")[0] ?? "TD";
  return part.slice(0, 2).toUpperCase();
}

export function App() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const [mobileOpen, setMobileOpen] = useState(false);

  const [dark, setDark] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    const saved = window.localStorage.getItem("tdrive-theme");
    if (saved === "dark") return true;
    if (saved === "light") return false;
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      window.localStorage.setItem("tdrive-theme", dark ? "dark" : "light");
    } catch {
      // ignore storage errors
    }
  }, [dark]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const { data: authStatus, isLoading: authLoading, isError: authError } = useQuery({
    queryKey: ["auth-status"],
    queryFn: fetchAuthStatus,
    retry: false,
  });

  useJobEvents(Boolean(authStatus?.authenticated));

  if (authLoading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-canvas text-muted">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand text-brand-fg shadow-card">
          <HardDrive className="h-5 w-5" />
        </div>
        <p className="text-sm font-medium">Loading Telegram Drive…</p>
      </div>
    );
  }

  if (authError || !authStatus) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas p-6 text-center">
        <div className="max-w-md rounded-2xl border border-warm/30 bg-warm-soft p-6">
          <h1 className="text-base font-semibold text-ink">Backend Unreachable</h1>
          <p className="mt-1.5 text-sm text-muted">
            Could not verify authentication status. Confirm the API service is running and try refreshing.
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

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-4 py-5">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand text-brand-fg shadow-card">
            <HardDrive className="h-4 w-4" />
          </div>
          <div className="leading-tight">
            <span className="block text-sm font-semibold tracking-tight text-ink">Telegram Drive</span>
            <span className="block text-[11px] font-medium text-muted">Personal Vault</span>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setDark((prev) => !prev)}
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
          className="rounded-xl border border-line bg-surface p-1.5 text-muted transition-colors hover:text-ink"
        >
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-4" aria-label="Primary navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted/80">
              {group.label}
            </p>
            <div className="space-y-0.5">
              {group.items.map(({ to, label, icon: Icon }) => {
                const active = location.pathname === to;
                return (
                  <Link
                    key={to}
                    to={to}
                    className={`flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm font-medium transition-colors ${
                      active
                        ? "bg-brand-soft text-brand"
                        : "text-muted hover:bg-surface/70 hover:text-ink"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-line p-3">
        <div className="flex items-center gap-2.5 rounded-xl bg-surface/70 p-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-xs font-semibold text-brand">
            {getInitials(authStatus.user?.email)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium text-ink">{authStatus.user?.email}</p>
            <p className="text-[11px] capitalize text-muted">{authStatus.user?.role ?? "owner"}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            title="Sign out"
            aria-label="Sign out"
            className="rounded-lg p-1.5 text-muted transition-colors hover:bg-danger-soft hover:text-danger"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen flex-col bg-canvas md:flex-row">
      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-rail/95 px-4 py-3 backdrop-blur md:hidden">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="rounded-lg p-1.5 text-ink hover:bg-surface"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="text-sm font-semibold tracking-tight text-ink">Telegram Drive</span>
        </div>
        <button
          type="button"
          onClick={() => setDark((prev) => !prev)}
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
          className="rounded-lg border border-line bg-surface p-1.5 text-muted"
        >
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </header>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/40 backdrop-blur-[1px]" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 w-72 max-w-[85vw] border-r border-line bg-rail shadow-pop">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="absolute right-3 top-3 rounded-lg p-1.5 text-muted hover:bg-surface hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Desktop persistent rail */}
      <aside className="hidden md:sticky md:top-0 md:flex md:h-screen md:w-64 md:shrink-0 md:flex-col md:border-r md:border-line md:bg-rail">
        {sidebarContent}
      </aside>

      {/* Main content area */}
      <main className="flex-1 px-4 py-6 sm:px-6 md:px-10 md:py-8">
        <div className="mx-auto max-w-6xl">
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
