import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, UploadCloud, XCircle } from "lucide-react";
import { ChangeEvent, useState } from "react";
import { ApiError } from "../api/client";
import { cancelJob, completeUpload, fetchJobs, initUpload, retryJob, uploadPart } from "../api/uploads";

interface LocalTransfer {
  name: string;
  size: number;
  pct: number;
  stage: string;
  error?: string;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const k = 1024;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let val = bytes / k;
  let i = 0;
  while (val >= k && i < units.length - 1) {
    val /= k;
    i++;
  }
  return `${val.toFixed(1)} ${units[i]}`;
}

export function UploadsPage() {
  const queryClient = useQueryClient();
  const [transfers, setTransfers] = useState<LocalTransfer[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: jobs } = useQuery({
    queryKey: ["jobs", "upload"],
    queryFn: () => fetchJobs("upload"),
    refetchInterval: 2500,
  });

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    setFeedback(null);

    for (const file of Array.from(fileList)) {
      if (file.size === 0) {
        setFeedback(`Skipped empty file "${file.name}".`);
        continue;
      }

      setTransfers((prev) => [{ name: file.name, size: file.size, pct: 0, stage: "Initializing..." }, ...prev]);

      try {
        const session = await initUpload(file);
        for (let i = 0; i < session.total_parts; i++) {
          const start = i * session.part_size_bytes;
          const end = Math.min(file.size, start + session.part_size_bytes);
          await uploadPart(session.id, i, file.slice(start, end));
          const pct = Math.round(((i + 1) / session.total_parts) * 100);
          setTransfers((prev) =>
            prev.map((t) => (t.name === file.name && t.size === file.size ? { ...t, pct, stage: "Uploading parts..." } : t))
          );
        }

        await completeUpload(session.id);
        setTransfers((prev) =>
          prev.map((t) => (t.name === file.name && t.size === file.size ? { ...t, pct: 100, stage: "Queued for Telegram" } : t))
        );
        await queryClient.invalidateQueries({ queryKey: ["jobs", "upload"] });
      } catch (err) {
        const message = err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Upload failed.";
        setTransfers((prev) =>
          prev.map((t) => (t.name === file.name && t.size === file.size ? { ...t, stage: "Failed", error: message } : t))
        );
      }
    }
  }

  function onFileInput(e: ChangeEvent<HTMLInputElement>) {
    void handleFiles(e.target.files);
    e.target.value = "";
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Upload Queue</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Files transfer in resumable parts to the backend and are processed into Telegram by background workers.
        </p>
      </div>

      <label
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          void handleFiles(e.dataTransfer.files);
        }}
        className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-white px-6 py-10 text-center transition-colors hover:border-sky-500 dark:border-slate-700 dark:bg-slate-900 dark:hover:border-sky-400"
      >
        <UploadCloud className="h-8 w-8 text-sky-600 dark:text-sky-400" />
        <span className="mt-2 text-sm font-medium">Drop files here or click to browse</span>
        <span className="mt-1 text-xs text-slate-500">Supports multiple files with resumable chunked browser transfer</span>
        <input type="file" multiple className="hidden" onChange={onFileInput} />
      </label>

      {feedback && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
          {feedback}
        </div>
      )}

      {transfers.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-medium">Browser Transfer Progress</h2>
          <ul className="mt-3 space-y-3">
            {transfers.map((t, idx) => (
              <li key={`${t.name}-${idx}`} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="font-medium truncate">{t.name}</span>
                  <span className="text-slate-500">
                    {t.stage} ({t.pct}%)
                  </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div className="h-full bg-sky-600 transition-all" style={{ width: `${t.pct}%` }} />
                </div>
                {t.error && <p className="text-xs text-red-600 dark:text-red-400">{t.error}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-base font-medium">Background Upload Jobs</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Progress</th>
                <th className="py-2 pr-4">Attempts</th>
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
                  <td className="py-2.5 pr-4 text-xs">{job.attempt_count}</td>
                  <td className="py-2.5 pr-4 text-xs text-red-600 dark:text-red-400">{job.last_error ?? "—"}</td>
                  <td className="py-2.5 text-right">
                    <div className="inline-flex gap-1.5">
                      {(job.status === "failed" || job.status === "cancelled") && (
                        <button
                          type="button"
                          onClick={async () => {
                            await retryJob(job.id);
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "upload"] });
                          }}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                        >
                          <RotateCcw className="h-3 w-3" /> Retry
                        </button>
                      )}
                      {job.status !== "completed" && job.status !== "cancelled" && (
                        <button
                          type="button"
                          onClick={async () => {
                            await cancelJob(job.id);
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "upload"] });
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
                  <td colSpan={5} className="py-6 text-center text-xs text-slate-500">
                    No upload jobs yet.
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
