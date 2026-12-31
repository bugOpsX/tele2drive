import { useQuery } from "@tanstack/react-query";
import { fetchDashboardSummary, formatBytes } from "../api/drive";

export function StoragePage() {
  const { data } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Storage Overview</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Metrics below reflect strictly the files indexed in your PostgreSQL metadata store. No Telegram quota numbers are fabricated.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs font-medium uppercase text-slate-500">Total Indexed Storage</p>
          <p className="mt-2 text-2xl font-semibold">{data ? formatBytes(data.total_indexed_bytes) : "—"}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs font-medium uppercase text-slate-500">Single-Message Files</p>
          <p className="mt-2 text-2xl font-semibold">{data?.single_files_count ?? "—"}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs font-medium uppercase text-slate-500">Chunked Files (Manifest v1)</p>
          <p className="mt-2 text-2xl font-semibold">{data?.chunked_files_count ?? "—"}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-base font-medium">Active Storage Channel</h2>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
          {data?.default_channel_title ?? "No default storage channel configured."}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Detected per-file Telegram upload limit:{" "}
          {data?.telegram_max_upload_bytes ? formatBytes(data.telegram_max_upload_bytes) : "Connect Telegram to inspect."}
        </p>
      </div>
    </div>
  );
}
