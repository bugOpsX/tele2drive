import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, Files, HardDrive, Send, UploadCloud } from "lucide-react";
import { Link } from "react-router-dom";
import { fetchDashboardSummary, formatBytes } from "../api/drive";
import { fetchHealth } from "../api/health";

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

export function DashboardPage() {
  const { data: health, isLoading: healthLoading, isError: healthError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: 1,
    refetchInterval: 30_000,
  });

  const { data: summary } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
    refetchInterval: 10_000,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Real-time summary of your indexed Telegram Drive files, transfers, and service status.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2 text-xs font-medium uppercase text-slate-500">
            <Files className="h-4 w-4 text-sky-600" /> Indexed Files
          </div>
          <div className="mt-2 text-2xl font-semibold">{summary?.total_indexed_files ?? "—"}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2 text-xs font-medium uppercase text-slate-500">
            <HardDrive className="h-4 w-4 text-sky-600" /> Indexed Size
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {summary ? formatBytes(summary.total_indexed_bytes) : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2 text-xs font-medium uppercase text-slate-500">
            <UploadCloud className="h-4 w-4 text-emerald-600" /> Active Transfers
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {summary ? summary.active_uploads + summary.active_downloads : "—"}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2 text-xs font-medium uppercase text-slate-500">
            <AlertTriangle className="h-4 w-4 text-amber-600" /> Failed Jobs
          </div>
          <div className="mt-2 text-2xl font-semibold">{summary?.failed_jobs ?? "—"}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <Send className="h-5 w-5 text-sky-600 dark:text-sky-400" />
              <h2 className="text-base font-medium">Telegram Storage</h2>
            </div>
            <StatusBadge
              label={summary?.telegram_connected ? "Connected" : "Disconnected"}
              ok={Boolean(summary?.telegram_connected)}
            />
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs text-slate-500">Default Channel</dt>
              <dd className="mt-1 font-medium truncate">{summary?.default_channel_title ?? "None configured"}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs text-slate-500">Upload Limit</dt>
              <dd className="mt-1 font-medium">
                {summary?.telegram_max_upload_bytes ? `${formatBytes(summary.telegram_max_upload_bytes)}/file` : "—"}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <Activity className="h-5 w-5 text-sky-600 dark:text-sky-400" />
              <h2 className="text-base font-medium">Backend Service Health</h2>
            </div>
            {healthLoading && <span className="text-xs text-slate-500">Checking...</span>}
            {healthError && <StatusBadge label="Unreachable" ok={false} />}
            {health && <StatusBadge label={health.status === "ok" ? "Operational" : "Degraded"} ok={health.status === "ok"} />}
          </div>
          <dl className="mt-4 grid grid-cols-3 gap-3 text-sm">
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs text-slate-500">API</dt>
              <dd className="mt-1 font-semibold">{health ? health.environment : healthError ? "offline" : "—"}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs text-slate-500">PostgreSQL</dt>
              <dd className="mt-1 font-semibold">{health ? health.database : healthError ? "unavailable" : "—"}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs text-slate-500">Redis</dt>
              <dd className="mt-1 font-semibold">{health ? health.redis : healthError ? "unavailable" : "—"}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-medium">Recent Files</h2>
          <Link to="/files" className="text-xs font-medium text-sky-600 hover:underline dark:text-sky-400">
            View all
          </Link>
        </div>
        <div className="mt-3 divide-y divide-slate-100 dark:divide-slate-800/60">
          {(summary?.recent_files ?? []).map((f) => (
            <div key={f.id} className="flex items-center justify-between py-2.5 text-sm">
              <span className="truncate font-medium">{f.original_filename}</span>
              <span className="shrink-0 text-xs text-slate-500">{formatBytes(f.size_bytes)}</span>
            </div>
          ))}
          {(!summary?.recent_files || summary.recent_files.length === 0) && (
            <p className="py-4 text-center text-xs text-slate-500">No indexed files yet. Upload one in Upload Queue.</p>
          )}
        </div>
      </div>
    </div>
  );
}
