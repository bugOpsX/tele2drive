import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, UploadCloud, XCircle } from "lucide-react";
import { ChangeEvent, useState } from "react";
import { ApiError } from "../api/client";
import { formatBytes } from "../api/drive";
import { cancelJob, completeUpload, fetchJobs, initUpload, retryJob, uploadPart } from "../api/uploads";

interface LocalTransfer {
  name: string;
  size: number;
  pct: number;
  stage: string;
  error?: string;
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

      setTransfers((prev) => [{ name: file.name, size: file.size, pct: 0, stage: "Initializing…" }, ...prev]);

      try {
        const session = await initUpload(file);
        for (let i = 0; i < session.total_parts; i++) {
          const start = i * session.part_size_bytes;
          const end = Math.min(file.size, start + session.part_size_bytes);
          await uploadPart(session.id, i, file.slice(start, end));
          const pct = Math.round(((i + 1) / session.total_parts) * 100);
          setTransfers((prev) =>
            prev.map((t) =>
              t.name === file.name && t.size === file.size ? { ...t, pct, stage: "Transferring parts…" } : t
            )
          );
        }

        await completeUpload(session.id);
        setTransfers((prev) =>
          prev.map((t) =>
            t.name === file.name && t.size === file.size ? { ...t, pct: 100, stage: "Queued for Telegram" } : t
          )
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
        <p className="text-xs font-semibold uppercase tracking-wider text-brand">Transfers</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Upload Queue</h1>
        <p className="mt-1 text-sm text-muted">
          Files transfer in resumable parts and are processed into your private Telegram channel by background workers.
        </p>
      </div>

      <label
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          void handleFiles(e.dataTransfer.files);
        }}
        className="td-card flex cursor-pointer flex-col items-center justify-center border-2 border-dashed border-line bg-surface-subtle/50 px-6 py-12 text-center transition-colors hover:border-brand hover:bg-brand-soft/30"
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-soft text-brand">
          <UploadCloud className="h-6 w-6" />
        </div>
        <span className="mt-3 text-sm font-semibold text-ink">Drop files here or click to browse</span>
        <span className="mt-1 text-xs text-muted">Supports multiple files · resumable 16 MiB parts · SHA-256 verified</span>
        <input type="file" multiple className="hidden" onChange={onFileInput} />
      </label>

      {feedback && (
        <div className="rounded-xl border border-warm/30 bg-warm-soft px-4 py-2.5 text-sm text-warm">{feedback}</div>
      )}

      {transfers.length > 0 && (
        <div className="td-card p-5">
          <h2 className="text-sm font-semibold text-ink">Browser Transfer Progress</h2>
          <ul className="mt-3.5 space-y-3.5">
            {transfers.map((t, idx) => (
              <li key={`${t.name}-${idx}`} className="space-y-1.5">
                <div className="flex justify-between gap-4 text-xs">
                  <span className="truncate font-medium text-ink">{t.name}</span>
                  <span className="shrink-0 font-mono text-muted tabular-nums">
                    {t.stage} · {t.pct}%
                  </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-surface-subtle">
                  <div className="h-full rounded-full bg-brand transition-all duration-300" style={{ width: `${t.pct}%` }} />
                </div>
                {t.error && <p className="text-xs text-danger">{t.error}</p>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="td-card overflow-hidden">
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-base font-semibold text-ink">Background Upload Jobs</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface-subtle/60 text-[11px] font-semibold uppercase tracking-wide text-muted">
                <th className="px-5 py-3">Status</th>
                <th className="px-4 py-3">Progress</th>
                <th className="px-4 py-3">Attempts</th>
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
                  <td className="px-4 py-3 font-mono text-xs text-muted tabular-nums">{job.attempt_count}</td>
                  <td className="px-4 py-3 text-xs text-danger">{job.last_error ?? "—"}</td>
                  <td className="px-5 py-3 text-right">
                    <div className="inline-flex gap-1.5">
                      {(job.status === "failed" || job.status === "cancelled") && (
                        <button
                          type="button"
                          onClick={async () => {
                            await retryJob(job.id);
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "upload"] });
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
                            await queryClient.invalidateQueries({ queryKey: ["jobs", "upload"] });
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
                  <td colSpan={5} className="px-5 py-10 text-center text-xs text-muted">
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
