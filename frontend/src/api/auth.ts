import { apiRequest, setCsrfToken } from "./client";

export interface UserPublic {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthStatusResponse {
  initialized: boolean;
  authenticated: boolean;
  user: UserPublic | null;
  csrf_token: string | null;
}

export interface AuthSessionResponse {
  user: UserPublic;
  csrf_token: string;
}

export interface OwnerSettings {
  preferred_chunk_bytes: number;
  staging_retention_minutes: number;
  theme_preference: "system" | "light" | "dark";
  max_concurrent_transfers: number;
  updated_at: string;
}

export interface AuditLogEntry {
  id: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  ip_address: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export async function fetchAuthStatus(): Promise<AuthStatusResponse> {
  const status = await apiRequest<AuthStatusResponse>("/api/v1/auth/status");
  if (status.csrf_token) {
    setCsrfToken(status.csrf_token);
  }
  return status;
}

export async function setupOwner(email: string, password: string): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/api/v1/auth/setup", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setCsrfToken(res.csrf_token);
  return res;
}

export async function loginOwner(email: string, password: string): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setCsrfToken(res.csrf_token);
  return res;
}

export async function logoutOwner(): Promise<void> {
  await apiRequest<{ message: string }>("/api/v1/auth/logout", { method: "POST" });
  setCsrfToken(null);
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export async function fetchSettings(): Promise<OwnerSettings> {
  return apiRequest<OwnerSettings>("/api/v1/settings");
}

export async function updateSettings(patch: Partial<Omit<OwnerSettings, "updated_at">>): Promise<OwnerSettings> {
  return apiRequest<OwnerSettings>("/api/v1/settings", {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function fetchAuditLogs(limit = 25): Promise<AuditLogEntry[]> {
  return apiRequest<AuditLogEntry[]>(`/api/v1/audit-logs?limit=${limit}`);
}
