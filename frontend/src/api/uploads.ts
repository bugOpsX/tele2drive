import { apiRequest } from "./client";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)tdrive_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export interface UploadSession {
  id: string;
  filename: string;
  mime_type: string;
  total_size_bytes: number;
  part_size_bytes: number;
  total_parts: number;
  received_parts: number[];
  status: string;
  storage_channel_id: string;
  expires_at: string;
}

export interface Job {
  id: string;
  file_id: string | null;
  upload_session_id: string | null;
  job_type: string;
  status: string;
  bytes_processed: number;
  bytes_total: number;
  attempt_count: number;
  last_error: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export async function initUpload(file: File): Promise<UploadSession> {
  return apiRequest<UploadSession>("/api/v1/uploads/init", {
    method: "POST",
    body: JSON.stringify({
      filename: file.name,
      mime_type: file.type || "application/octet-stream",
      total_size_bytes: file.size,
    }),
  });
}

export async function uploadPart(uploadId: string, partIndex: number, blob: Blob): Promise<void> {
  const headers = new Headers();
  headers.set("Content-Type", "application/octet-stream");
  const csrf = readCsrfCookie();
  if (csrf) headers.set("X-CSRF-Token", csrf);

  const res = await fetch(`${API_BASE_URL}/api/v1/uploads/${uploadId}/parts/${partIndex}`, {
    method: "PUT",
    headers,
    body: blob,
    credentials: "include",
  });
  if (!res.ok) {
    throw new Error(`Failed to upload part ${partIndex} (${res.status})`);
  }
}

export async function completeUpload(uploadId: string): Promise<{ upload_id: string; job: Job; message: string }> {
  return apiRequest(`/api/v1/uploads/${uploadId}/complete`, { method: "POST" });
}

export async function fetchJobs(jobType?: string): Promise<Job[]> {
  const query = jobType ? `?job_type=${encodeURIComponent(jobType)}` : "";
  return apiRequest<Job[]>(`/api/v1/jobs${query}`);
}

export async function retryJob(jobId: string): Promise<Job> {
  return apiRequest<Job>(`/api/v1/jobs/${jobId}/retry`, { method: "POST" });
}

export async function cancelJob(jobId: string): Promise<Job> {
  return apiRequest<Job>(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" });
}
