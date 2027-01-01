import { useQuery } from "@tanstack/react-query";
import { HardDrive, Layers, FileText, Send } from "lucide-react";
import { fetchDashboardSummary, formatBytes } from "../api/drive";

export function StoragePage() {
  const { data } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchDashboardSummary,
  });

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-brand">System</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Storage Overview</h1>
        <p className="mt-1 text-sm text-muted">
          Metrics reflect strictly the files indexed in PostgreSQL. No Telegram storage capacity figures are fabricated.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium uppercase tracking-wide text-muted">Total Indexed Storage</p>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <HardDrive className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {data ? formatBytes(data.total_indexed_bytes) : "—"}
          </p>
        </div>

        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium uppercase tracking-wide text-muted">Single-Message Files</p>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-surface-subtle text-muted">
              <FileText className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {data?.single_files_count ?? "—"}
          </p>
        </div>

        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium uppercase tracking-wide text-muted">Chunked (Manifest v1)</p>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <Layers className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {data?.chunked_files_count ?? "—"}
          </p>
        </div>
      </div>

      <div className="td-card p-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
            <Send className="h-4 w-4" />
          </div>
          <h2 className="text-base font-semibold text-ink">Active Storage Channel</h2>
        </div>
        <p className="mt-3 text-sm font-medium text-ink">
          {data?.default_channel_title ?? "No default storage channel configured."}
        </p>
        <p className="mt-1 text-xs text-muted">
          Detected per-file Telegram upload limit:{" "}
          <span className="font-mono text-ink">
            {data?.telegram_max_upload_bytes ? formatBytes(data.telegram_max_upload_bytes) : "Connect Telegram to inspect."}
          </span>
        </p>
      </div>
    </div>
  );
}
