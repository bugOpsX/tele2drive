import { apiRequest } from "./client";

export interface TelegramAccountPublic {
  id: string;
  tg_user_id: number | null;
  username: string | null;
  phone_masked: string;
  is_premium: boolean;
  max_upload_bytes: number;
  status: string;
  last_verified_at: string | null;
}

export interface TelegramStatusResponse {
  configured: boolean;
  connected: boolean;
  login_stage: "none" | "awaiting_code" | "awaiting_2fa";
  account: TelegramAccountPublic | null;
}

export interface TelegramAuthStepResponse {
  status: "awaiting_code" | "awaiting_2fa" | "connected";
  message: string;
  account: TelegramAccountPublic | null;
}

export async function fetchTelegramStatus(): Promise<TelegramStatusResponse> {
  return apiRequest<TelegramStatusResponse>("/api/v1/telegram/status");
}

export async function startTelegramLogin(phone: string): Promise<TelegramAuthStepResponse> {
  return apiRequest<TelegramAuthStepResponse>("/api/v1/telegram/auth/start", {
    method: "POST",
    body: JSON.stringify({ phone }),
  });
}

export async function verifyTelegramCode(code: string): Promise<TelegramAuthStepResponse> {
  return apiRequest<TelegramAuthStepResponse>("/api/v1/telegram/auth/verify-code", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export async function verifyTelegram2FA(password: string): Promise<TelegramAuthStepResponse> {
  return apiRequest<TelegramAuthStepResponse>("/api/v1/telegram/auth/verify-2fa", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export async function refreshTelegramLimits(): Promise<TelegramAccountPublic> {
  return apiRequest<TelegramAccountPublic>("/api/v1/telegram/refresh-limits", { method: "POST" });
}

export async function disconnectTelegram(): Promise<{ message: string }> {
  return apiRequest<{ message: string }>("/api/v1/telegram/disconnect", { method: "POST" });
}
