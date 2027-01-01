import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, RotateCcw, XCircle } from "lucide-react";
import { downloadStreamUrl, formatBytes } from "../api/drive";
import { cancelJob, fetchJobs, retryJob } from "../api/uploads";

export function DownloadsPage() {
  const queryClient = useQueryClient();
  const { data: jobs } = useQuery({
    queryKey: ["jobs", "download"],
    queryFn: () => fetchJobs("download"),
    refetchInterval: 2500,
  });

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-brand">Transfers</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Download Queue</h1>
        <p className="mt-1 text-sm text-muted">
          Workers fetch messages from Telegram, verify SHA-256 integrity, reconstruct split files, and stream them to you.
        </p>
      </div>

      <div className="td-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface-subtle/60 text-[11px] font-semibold uppercase tracking-wide text-muted">
                <th className="px-5 py-3">Status</th>
                <th className="px-4 py-3">Progress</th>
                <th className="px-4 py-3">Error</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {(jobs ?? []).map((job) => (
                <tr key={job.id} className="transition-colors hover:bg-surface-subtle/60">
                  <td className="px-5 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        job.status === "completed"
                          ? "bg-ok-soft text-ok"
                          : job.status === "failed"
                            ? "bg-danger-soft text-danger"
                            : "bg-warm-soft text-warm"
                      }`}
                    >
                      {job.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-muted tabular-nums">
                    {formatBytes(job.bytes_processed)} / {formatBytes(job.bytes_total)}
                  </td>
                  <td className="px-4 py-3 text-xs text-danger">{job.last_error ?? "—"}</td>
                  <td className="px-5 py-3 text-right">
                    <div className="inline-flex gap-1.5">
                      {job.status === "completed" && job.file_id && (
                        <a
                          href={downloadStreamUrl(job.file_id, job.id)}
                          className="td-btn-primary px-3 py-1.5 text-xs"
                        >
                          <Download className="h-3.5 w-3.5" /> Save File
                        </a>
                      )}
                      {(job.status === "failed" || job.status === "cancelled") && (
                        <button
                          type="button"
                          onClick={async () => {
                            await retryJob(job.id);
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "download"] });
                          }}
                          className="td-btn-secondary px-2.5 py-1 text-xs"
                        >
                          <RotateCcw className="h-3 w-3" /> Retry
                        </button>
                      )}
                      {job.status !== "completed" && job.status !== "cancelled" && (
                        <button
                          type="button"
                          onClick={async () => {
                            await cancelJob(job.id);
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "download"] });
                          }}
                          className="td-btn-danger px-2.5 py-1"
                        >
                          <XCircle className="h-3 w-3" /> Cancel
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {jobs && jobs.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-5 py-10 text-center text-xs text-muted">
                    No download jobs yet. Start a download from My Files or Dashboard.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
