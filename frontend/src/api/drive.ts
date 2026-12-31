import { apiRequest } from "./client";
import type { Job } from "./uploads";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";

export interface FolderItem {
  id: string;
  parent_id: string | null;
  name: string;
  normalized_path: string;
  created_at: string;
}

export interface FileItem {
  id: string;
  folder_id: string | null;
  storage_channel_id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string | null;
  is_chunked: boolean;
  chunk_count: number;
  status: string;
  created_at: string;
}

export interface DashboardSummary {
  total_indexed_files: number;
  total_indexed_bytes: number;
  chunked_files_count: number;
  single_files_count: number;
  active_uploads: number;
  active_downloads: number;
  failed_jobs: number;
  telegram_connected: boolean;
  telegram_is_premium: boolean;
  telegram_max_upload_bytes: number | null;
  default_channel_title: string | null;
  recent_files: FileItem[];
}

export function formatBytes(bytes: number): string {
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

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  return apiRequest<DashboardSummary>("/api/v1/dashboard/summary");
}

export async function fetchFolders(parentId?: string | null): Promise<FolderItem[]> {
  const query = parentId ? `?parent_id=${encodeURIComponent(parentId)}` : "";
  return apiRequest<FolderItem[]>(`/api/v1/folders${query}`);
}

export async function createFolder(name: string, parentId?: string | null): Promise<FolderItem> {
  return apiRequest<FolderItem>("/api/v1/folders", {
    method: "POST",
    body: JSON.stringify({ name, parent_id: parentId ?? null }),
  });
}

export async function deleteFolder(folderId: string): Promise<void> {
  await apiRequest(`/api/v1/folders/${folderId}`, { method: "DELETE" });
}

export async function fetchFiles(params: { q?: string; folderId?: string | null; sort?: string } = {}): Promise<FileItem[]> {
  const sp = new URLSearchParams();
  if (params.q) sp.set("q", params.q);
  if (params.folderId) sp.set("folder_id", params.folderId);
  if (params.sort) sp.set("sort", params.sort);
  const qs = sp.toString();
  return apiRequest<FileItem[]>(`/api/v1/files${qs ? `?${qs}` : ""}`);
}

export async function renameFile(fileId: string, name: string): Promise<FileItem> {
  return apiRequest<FileItem>(`/api/v1/files/${fileId}`, {
    method: "PATCH",
    body: JSON.stringify({ original_filename: name }),
  });
}

export async function deleteFile(fileId: string): Promise<void> {
  await apiRequest(`/api/v1/files/${fileId}`, { method: "DELETE" });
}

export async function requestDownload(fileId: string): Promise<Job> {
  return apiRequest<Job>(`/api/v1/files/${fileId}/download`, { method: "POST" });
}

export function downloadStreamUrl(fileId: string, jobId: string): string {
  return `${API_BASE_URL}/api/v1/files/${fileId}/download/${jobId}/stream`;
}
