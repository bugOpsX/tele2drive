import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Folder, FolderPlus, Search, Trash2 } from "lucide-react";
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
      setFeedback({ kind: "ok", text: `Download queued for "${name}". Opening Download Queue...` });
      navigate("/downloads");
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not start download." });
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{foldersOnly ? "Folders" : "My Files"}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Browse, search, organize folders, and trigger verified downloads from Telegram.
          </p>
        </div>
        {folderId && (
          <button
            type="button"
            onClick={() => setFolderId(null)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            Back to Root
          </button>
        )}
      </div>

      {feedback && (
        <div
          className={`rounded-lg border px-4 py-2.5 text-sm ${
            feedback.kind === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-300"
              : "border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300"
          }`}
        >
          {feedback.text}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        {!foldersOnly && (
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search files by name..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm dark:border-slate-700 dark:bg-slate-900"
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
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 text-sm font-medium text-white hover:bg-sky-700"
          >
            <FolderPlus className="h-4 w-4" /> New Folder
          </button>
        </form>
      </div>

      {folders && folders.length > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {folders.map((folder) => (
            <div
              key={folder.id}
              className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <button
                type="button"
                onClick={() => setFolderId(folder.id)}
                className="flex flex-1 items-center gap-2.5 text-left text-sm font-medium hover:text-sky-600"
              >
                <Folder className="h-4 w-4 text-sky-600 dark:text-sky-400" />
                <span className="truncate">{folder.name}</span>
              </button>
              <button
                type="button"
                onClick={async () => {
                  await deleteFolder(folder.id);
                  await queryClient.invalidateQueries({ queryKey: ["folders"] });
                }}
                aria-label={`Delete folder ${folder.name}`}
                className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/30"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {!foldersOnly && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Size</th>
                  <th className="py-2 pr-4">Storage</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {(files ?? []).map((f) => (
                  <tr key={f.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                    <td className="py-2.5 pr-4 font-medium">{f.original_filename}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-500">{formatBytes(f.size_bytes)}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-500">
                      {f.is_chunked ? `${f.chunk_count} chunks` : "Single"}
                    </td>
                    <td className="py-2.5 pr-4">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium dark:bg-slate-800">
                        {f.status}
                      </span>
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1.5">
                        {f.status === "completed" && (
                          <button
                            type="button"
                            onClick={() => void handleDownload(f.id, f.original_filename)}
                            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                          >
                            <Download className="h-3.5 w-3.5" /> Download
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={async () => {
                            await deleteFile(f.id);
                            await queryClient.invalidateQueries({ queryKey: ["files"] });
                            await queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
                          }}
                          className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-1 text-xs text-red-700 hover:bg-red-50 dark:border-red-900/60 dark:text-red-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!isLoading && files && files.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-xs text-slate-500">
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
