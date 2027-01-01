import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Download,
  FileText,
  Files,
  FolderOpen,
  HardDrive,
  Layers,
  Send,
  UploadCloud,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { fetchDashboardSummary, formatBytes, requestDownload } from "../api/drive";
import { fetchHealth } from "../api/health";

function StatusPill({ label, tone }: { label: string; tone: "ok" | "warn" | "danger" }) {
  const styles =
    tone === "ok"
      ? "bg-ok-soft text-ok"
      : tone === "danger"
        ? "bg-danger-soft text-danger"
        : "bg-warm-soft text-warm";
  const dot = tone === "ok" ? "bg-ok" : tone === "danger" ? "bg-danger" : "bg-warm";

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${styles}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {label}
    </span>
  );
}

function HealthRow({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <div className="flex items-center justify-between rounded-xl border border-line/70 bg-surface-subtle px-3.5 py-2.5">
      <div className="flex items-center gap-2.5">
        <span className={`h-2 w-2 rounded-full ${ok ? "bg-ok" : "bg-warm"}`} />
        <span className="text-xs font-medium text-muted">{label}</span>
      </div>
      <span className="font-mono text-xs font-medium text-ink">{value}</span>
    </div>
  );
}

export function DashboardPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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

  async function handleQuickDownload(fileId: string) {
    setNotice(null);
    setDownloadingId(fileId);
    try {
      await requestDownload(fileId);
      await queryClient.invalidateQueries({ queryKey: ["jobs", "download"] });
      navigate("/downloads");
    } catch (err) {
      setNotice(err instanceof ApiError ? err.message : "Could not queue download.");
    } finally {
      setDownloadingId(null);
    }
  }

  const activeTransfers = summary ? summary.active_uploads + summary.active_downloads : 0;

  return (
    <div className="space-y-7">
      {/* Header + Quick Actions */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-brand">Overview</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Dashboard</h1>
          <p className="mt-1 text-sm text-muted">
            Monitor indexed vault storage, active background transfers, and Telegram connectivity.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/files" className="td-btn-secondary">
            <FolderOpen className="h-4 w-4" />
            Browse Files
          </Link>
          <Link to="/uploads" className="td-btn-primary">
            <UploadCloud className="h-4 w-4" />
            Upload Files
          </Link>
        </div>
      </div>

      {notice && (
        <div
          role="alert"
          className="rounded-xl border border-danger/25 bg-danger-soft px-4 py-2.5 text-sm text-danger"
        >
          {notice}
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">Indexed Files</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <Files className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {summary?.total_indexed_files ?? "—"}
          </p>
          <p className="mt-1 text-xs text-muted">
            {summary ? `${summary.single_files_count} single · ${summary.chunked_files_count} chunked` : "Loading…"}
          </p>
        </div>

        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">Indexed Storage</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
              <HardDrive className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {summary ? formatBytes(summary.total_indexed_bytes) : "—"}
          </p>
          <p className="mt-1 text-xs text-muted">Verified metadata index total</p>
        </div>

        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">Active Transfers</span>
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-ok-soft text-ok">
              <UploadCloud className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {summary ? activeTransfers : "—"}
          </p>
          <p className="mt-1 text-xs text-muted">
            {summary ? `${summary.active_uploads} uploads · ${summary.active_downloads} downloads` : "Loading…"}
          </p>
        </div>

        <div className="td-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wide text-muted">Failed Jobs</span>
            <div
              className={`flex h-8 w-8 items-center justify-center rounded-xl ${
                summary && summary.failed_jobs > 0 ? "bg-danger-soft text-danger" : "bg-surface-subtle text-muted"
              }`}
            >
              <AlertTriangle className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tracking-tight text-ink tabular-nums">
            {summary?.failed_jobs ?? "—"}
          </p>
          <p className="mt-1 text-xs text-muted">
            {summary && summary.failed_jobs > 0 ? (
              <Link to="/uploads" className="font-medium text-danger hover:underline">
                Review in queue →
              </Link>
            ) : (
              "All background tasks healthy"
            )}
          </p>
        </div>
      </div>

      {/* Main Content Split */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Recent Files (2 cols) */}
        <section className="td-card flex flex-col lg:col-span-2">
          <div className="flex items-center justify-between border-b border-line px-5 py-4">
            <div>
              <h2 className="text-base font-semibold text-ink">Recent Files</h2>
              <p className="text-xs text-muted">Latest items stored in your private Telegram channel</p>
            </div>
            <Link
              to="/files"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand hover:underline"
            >
              View all <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {summary?.recent_files && summary.recent_files.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line/70 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    <th className="px-5 py-3">File</th>
                    <th className="px-3 py-3">Mode</th>
                    <th className="px-3 py-3 text-right">Size</th>
                    <th className="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {summary.recent_files.map((f) => (
                    <tr key={f.id} className="transition-colors hover:bg-surface-subtle/70">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surface-subtle text-muted">
                            {f.is_chunked ? <Layers className="h-4 w-4 text-brand" /> : <FileText className="h-4 w-4" />}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate font-medium text-ink">{f.original_filename}</p>
                            <p className="text-[11px] text-muted">
                              {new Date(f.created_at).toLocaleDateString(undefined, {
                                month: "short",
                                day: "numeric",
                                year: "numeric",
                              })}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3.5">
                        <span className="inline-flex rounded-full bg-surface-subtle px-2 py-0.5 text-[11px] font-medium text-muted">
                          {f.is_chunked ? `${f.chunk_count} chunks` : "Single"}
                        </span>
                      </td>
                      <td className="px-3 py-3.5 text-right font-mono text-xs text-muted tabular-nums">
                        {formatBytes(f.size_bytes)}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <button
                          type="button"
                          disabled={downloadingId === f.id}
                          onClick={() => void handleQuickDownload(f.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink transition-colors hover:border-brand/40 hover:text-brand disabled:opacity-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                          {downloadingId === f.id ? "Queuing…" : "Download"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center px-6 py-12 text-center">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-soft text-brand">
                <UploadCloud className="h-5 w-5" />
              </div>
              <p className="mt-3 text-sm font-medium text-ink">No files indexed yet</p>
              <p className="mt-1 max-w-xs text-xs text-muted">
                Upload a file to store it securely inside your private Telegram channel with SHA-256 verification.
              </p>
              <Link to="/uploads" className="td-btn-primary mt-4">
                Upload your first file
              </Link>
            </div>
          )}
        </section>

        {/* Right rail cards */}
        <div className="space-y-5">
          {/* Telegram Vault */}
          <section className="td-card p-5">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-soft text-brand">
                  <Send className="h-4 w-4" />
                </div>
                <h2 className="text-sm font-semibold text-ink">Telegram Vault</h2>
              </div>
              <StatusPill
                label={summary?.telegram_connected ? "Connected" : "Disconnected"}
                tone={summary?.telegram_connected ? "ok" : "warn"}
              />
            </div>

            <dl className="mt-4 space-y-2.5">
              <div className="flex items-center justify-between rounded-xl border border-line/70 bg-surface-subtle px-3.5 py-2.5">
                <dt className="text-xs text-muted">Default Channel</dt>
                <dd className="max-w-[160px] truncate text-xs font-medium text-ink">
                  {summary?.default_channel_title ?? "Not configured"}
                </dd>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-line/70 bg-surface-subtle px-3.5 py-2.5">
                <dt className="text-xs text-muted">Upload Limit</dt>
                <dd className="font-mono text-xs font-medium text-ink tabular-nums">
                  {summary?.telegram_max_upload_bytes ? `${formatBytes(summary.telegram_max_upload_bytes)}/file` : "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-line/70 bg-surface-subtle px-3.5 py-2.5">
                <dt className="text-xs text-muted">Account Tier</dt>
                <dd className="text-xs font-medium text-ink">
                  {summary?.telegram_connected ? (summary.telegram_is_premium ? "Premium" : "Standard") : "—"}
                </dd>
              </div>
            </dl>

            <Link
              to="/telegram"
              className="td-btn-secondary mt-4 w-full text-xs"
            >
              Manage Telegram & Channels
            </Link>
          </section>

          {/* System Health */}
          <section className="td-card p-5">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-surface-subtle text-ink">
                  <Activity className="h-4 w-4" />
                </div>
                <h2 className="text-sm font-semibold text-ink">System Health</h2>
              </div>
              {healthLoading && <span className="text-xs text-muted">Checking…</span>}
              {healthError && <StatusPill label="Unreachable" tone="danger" />}
              {health && (
                <StatusPill
                  label={health.status === "ok" ? "Operational" : "Degraded"}
                  tone={health.status === "ok" ? "ok" : "warn"}
                />
              )}
            </div>

            <div className="mt-4 space-y-2">
              <HealthRow
                label="API Service"
                value={health ? health.environment : healthError ? "offline" : "—"}
                ok={Boolean(health && health.status === "ok")}
              />
              <HealthRow
                label="PostgreSQL"
                value={health ? health.database : healthError ? "unavailable" : "—"}
                ok={health?.database === "ok"}
              />
              <HealthRow
                label="Redis Broker"
                value={health ? health.redis : healthError ? "unavailable" : "—"}
                ok={health?.redis === "ok"}
              />
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
