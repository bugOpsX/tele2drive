import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, RefreshCw, Send, ShieldAlert, Unplug } from "lucide-react";
import { FormEvent, useState } from "react";
import { ApiError } from "../api/client";
import { StorageChannelsPanel } from "../components/StorageChannelsPanel";
import {
  disconnectTelegram,
  fetchTelegramStatus,
  refreshTelegramLimits,
  startTelegramLogin,
  verifyTelegram2FA,
  verifyTelegramCode,
} from "../api/telegram";

function formatBytes(bytes: number): string {
  const gib = bytes / (1024 * 1024 * 1024);
  if (gib >= 1) return `${gib.toFixed(2)} GiB`;
  return `${Math.round(bytes / (1024 * 1024))} MiB`;
}

export function TelegramPage() {
  const queryClient = useQueryClient();
  const { data: status, isLoading } = useQuery({
    queryKey: ["telegram-status"],
    queryFn: fetchTelegramStatus,
  });

  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [password2fa, setPassword2fa] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  async function refreshStatus() {
    await queryClient.invalidateQueries({ queryKey: ["telegram-status"] });
  }

  async function handleStart(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const res = await startTelegramLogin(phone);
      setFeedback({ kind: "ok", text: res.message });
      await refreshStatus();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Failed to send login code." });
    } finally {
      setBusy(false);
    }
  }

  async function handleVerifyCode(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const res = await verifyTelegramCode(code);
      setCode("");
      setFeedback({ kind: "ok", text: res.message });
      await refreshStatus();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Code verification failed." });
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify2FA(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const res = await verifyTelegram2FA(password2fa);
      setPassword2fa("");
      setFeedback({ kind: "ok", text: res.message });
      await refreshStatus();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "2FA verification failed." });
    } finally {
      setBusy(false);
    }
  }

  async function handleRefreshLimits() {
    setFeedback(null);
    setBusy(true);
    try {
      await refreshTelegramLimits();
      setFeedback({ kind: "ok", text: "Account limits refreshed." });
      await refreshStatus();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not refresh limits." });
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect() {
    setFeedback(null);
    setBusy(true);
    try {
      const res = await disconnectTelegram();
      setFeedback({ kind: "ok", text: res.message });
      await refreshStatus();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not disconnect." });
    } finally {
      setBusy(false);
    }
  }

  if (isLoading) {
    return <p className="text-sm text-slate-500">Loading Telegram connection status...</p>;
  }

  const stage = status?.login_stage ?? "none";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Telegram Connection</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Connect your personal Telegram account via MTProto. API credentials and encrypted sessions stay strictly server-side.
        </p>
      </div>

      {!status?.configured && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-200">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-medium">Server-side Telegram credentials not configured</p>
            <p className="mt-1 text-xs opacity-90">
              Set <code>TELEGRAM_API_ID</code>, <code>TELEGRAM_API_HASH</code>, and a valid base64 32-byte{" "}
              <code>SESSION_ENCRYPTION_KEY</code> in your server <code>.env</code> file, then restart <code>api</code> and{" "}
              <code>worker</code>.
            </p>
          </div>
        </div>
      )}

      {feedback && (
        <div
          role="alert"
          className={`rounded-xl border px-4 py-3 text-sm ${
            feedback.kind === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-300"
              : "border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {status?.connected && status.account ? (
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
              <h2 className="text-base font-medium">Account Connected</h2>
              {status.account.is_premium && (
                <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-medium text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300">
                  Premium
                </span>
              )}
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleRefreshLimits}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Limits
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleDisconnect}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-60 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300"
              >
                <Unplug className="h-3.5 w-3.5" />
                Disconnect
              </button>
            </div>
          </div>

          <dl className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Phone</dt>
              <dd className="mt-1 text-sm font-semibold">{status.account.phone_masked}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Username / ID</dt>
              <dd className="mt-1 text-sm font-semibold">
                {status.account.username ? `@${status.account.username}` : status.account.tg_user_id}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-950/60">
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Detected Upload Limit</dt>
              <dd className="mt-1 text-sm font-semibold">{formatBytes(status.account.max_upload_bytes)} / file</dd>
            </div>
          </dl>
          </div>
          <StorageChannelsPanel />
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          {stage === "none" && (
            <form onSubmit={handleStart} className="max-w-md space-y-4">
              <h2 className="text-base font-medium">Step 1: Enter Phone Number</h2>
              <div>
                <label htmlFor="tg-phone" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                  Phone Number (E.164 format)
                </label>
                <input
                  id="tg-phone"
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+15551234567"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <button
                type="submit"
                disabled={busy || !status?.configured}
                className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60"
              >
                <Send className="h-4 w-4" />
                Send Login Code
              </button>
            </form>
          )}

          {stage === "awaiting_code" && (
            <form onSubmit={handleVerifyCode} className="max-w-md space-y-4">
              <h2 className="text-base font-medium">Step 2: Enter Telegram Code</h2>
              <div>
                <label htmlFor="tg-code" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                  Verification Code (OTP)
                </label>
                <input
                  id="tg-code"
                  type="text"
                  required
                  inputMode="numeric"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder="12345"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60"
              >
                Verify Code
              </button>
            </form>
          )}

          {stage === "awaiting_2fa" && (
            <form onSubmit={handleVerify2FA} className="max-w-md space-y-4">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-5 w-5 text-sky-600 dark:text-sky-400" />
                <h2 className="text-base font-medium">Step 3: Two-Factor Authentication</h2>
              </div>
              <div>
                <label htmlFor="tg-2fa" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                  Telegram Cloud Password
                </label>
                <input
                  id="tg-2fa"
                  type="password"
                  required
                  value={password2fa}
                  onChange={(e) => setPassword2fa(e.target.value)}
                  placeholder="Enter your 2FA password"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60"
              >
                Complete Connection
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
