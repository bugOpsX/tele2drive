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
        <h1 className="text-2xl font-semibold tracking-tight">Download Queue</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Workers retrieve messages from Telegram, verify SHA-256 integrity, reconstruct split files, and stream them to your browser.
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Progress</th>
                <th className="py-2 pr-4">Error</th>
                <th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(jobs ?? []).map((job) => (
                <tr key={job.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                  <td className="py-2.5 pr-4">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium dark:bg-slate-800">
                      {job.status}
                    </span>
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-slate-600 dark:text-slate-300">
                    {formatBytes(job.bytes_processed)} / {formatBytes(job.bytes_total)}
                  </td>
                  <td className="py-2.5 pr-4 text-xs text-red-600 dark:text-red-400">{job.last_error ?? "—"}</td>
                  <td className="py-2.5 text-right">
                    <div className="inline-flex gap-1.5">
                      {job.status === "completed" && job.file_id && (
                        <a
                          href={downloadStreamUrl(job.file_id, job.id)}
                          className="inline-flex items-center gap-1 rounded bg-sky-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-sky-700"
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
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-50 dark:border-slate-700"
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
                          className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50 dark:border-red-900/60 dark:text-red-300"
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
                  <td colSpan={4} className="py-6 text-center text-xs text-slate-500">
                    No download jobs yet. Start a download from My Files.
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
