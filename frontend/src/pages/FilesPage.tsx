import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, FileText, Folder, FolderPlus, Layers, Search, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import {
  createFolder,
  deleteFile,
  deleteFolder,
  fetchFiles,
  fetchFolders,
  formatBytes,
  requestDownload,
} from "../api/drive";

export function FilesPage({ foldersOnly = false }: { foldersOnly?: boolean }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [folderId, setFolderId] = useState<string | null>(null);
  const [newFolderName, setNewFolderName] = useState("");
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const { data: folders } = useQuery({
    queryKey: ["folders", folderId],
    queryFn: () => fetchFolders(folderId),
  });
  const { data: files, isLoading } = useQuery({
    queryKey: ["files", search, folderId],
    queryFn: () => fetchFiles({ q: search || undefined, folderId }),
    enabled: !foldersOnly,
  });

  async function handleCreateFolder(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    try {
      await createFolder(newFolderName, folderId);
      setNewFolderName("");
      await queryClient.invalidateQueries({ queryKey: ["folders"] });
      setFeedback({ kind: "ok", text: "Folder created." });
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not create folder." });
    }
  }

  async function handleDownload(fileId: string, name: string) {
    setFeedback(null);
    try {
      await requestDownload(fileId);
      await queryClient.invalidateQueries({ queryKey: ["jobs", "download"] });
      setFeedback({ kind: "ok", text: `Download queued for "${name}".` });
      navigate("/downloads");
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not start download." });
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-brand">Workspace</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            {foldersOnly ? "Folders" : "My Files"}
          </h1>
          <p className="mt-1 text-sm text-muted">
            Browse, search, organize folders, and trigger verified downloads from Telegram.
          </p>
        </div>
        {folderId && (
          <button type="button" onClick={() => setFolderId(null)} className="td-btn-secondary">
            <ArrowLeft className="h-4 w-4" />
            Back to Root
          </button>
        )}
      </div>

      {feedback && (
        <div
          className={`rounded-xl border px-4 py-2.5 text-sm ${
            feedback.kind === "ok"
              ? "border-ok/25 bg-ok-soft text-ok"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {feedback.text}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        {!foldersOnly && (
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-2.5 h-4 w-4 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search files by name…"
              className="td-input bg-surface pl-10"
            />
          </div>
        )}
        <form onSubmit={handleCreateFolder} className="flex gap-2">
          <input
            type="text"
            required
            value={newFolderName}
            onChange={(e) => setNewFolderName(e.target.value)}
            placeholder="New folder name"
            className="td-input w-48 bg-surface sm:w-56"
          />
          <button type="submit" className="td-btn-primary shrink-0">
            <FolderPlus className="h-4 w-4" />
            New Folder
          </button>
        </form>
      </div>

      {folders && folders.length > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {folders.map((folder) => (
            <div
              key={folder.id}
              className="td-card flex items-center justify-between p-3.5 transition-colors hover:border-brand/40"
            >
              <button
                type="button"
                onClick={() => setFolderId(folder.id)}
                className="flex flex-1 items-center gap-3 text-left text-sm font-medium text-ink"
              >
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-soft text-brand">
                  <Folder className="h-4 w-4" />
                </div>
                <span className="truncate">{folder.name}</span>
              </button>
              <button
                type="button"
                onClick={async () => {
                  await deleteFolder(folder.id);
                  await queryClient.invalidateQueries({ queryKey: ["folders"] });
                }}
                aria-label={`Delete folder ${folder.name}`}
                className="rounded-lg p-1.5 text-muted transition-colors hover:bg-danger-soft hover:text-danger"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {!foldersOnly && (
        <div className="td-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-subtle/60 text-[11px] font-semibold uppercase tracking-wide text-muted">
                  <th className="px-5 py-3">Name</th>
                  <th className="px-4 py-3 text-right">Size</th>
                  <th className="px-4 py-3">Storage</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {(files ?? []).map((f) => (
                  <tr key={f.id} className="transition-colors hover:bg-surface-subtle/60">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-surface-subtle text-muted">
                          {f.is_chunked ? <Layers className="h-4 w-4 text-brand" /> : <FileText className="h-4 w-4" />}
                        </div>
                        <span className="font-medium text-ink">{f.original_filename}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono text-xs text-muted tabular-nums">
                      {formatBytes(f.size_bytes)}
                    </td>
                    <td className="px-4 py-3.5 text-xs text-muted">
                      {f.is_chunked ? `${f.chunk_count} chunks` : "Single"}
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          f.status === "completed"
                            ? "bg-ok-soft text-ok"
                            : f.status === "failed"
                              ? "bg-danger-soft text-danger"
                              : "bg-warm-soft text-warm"
                        }`}
                      >
                        {f.status}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="inline-flex gap-1.5">
                        {f.status === "completed" && (
                          <button
                            type="button"
                            onClick={() => void handleDownload(f.id, f.original_filename)}
                            className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink transition-colors hover:border-brand/40 hover:text-brand"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={async () => {
                            await deleteFile(f.id);
                            await queryClient.invalidateQueries({ queryKey: ["files"] });
                            await queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
                          }}
                          aria-label={`Delete ${f.original_filename}`}
                          className="rounded-lg border border-danger/20 bg-danger-soft p-1.5 text-danger transition-colors hover:border-danger/40"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!isLoading && files && files.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-5 py-10 text-center text-xs text-muted">
                      No files indexed here yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
