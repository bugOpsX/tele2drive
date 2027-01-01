import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, RefreshCw, Send, ShieldAlert, Unplug } from "lucide-react";
import { FormEvent, useState } from "react";
import { ApiError } from "../api/client";
import {
  disconnectTelegram,
  fetchTelegramStatus,
  refreshTelegramLimits,
  startTelegramLogin,
  verifyTelegram2FA,
  verifyTelegramCode,
} from "../api/telegram";
import { StorageChannelsPanel } from "../components/StorageChannelsPanel";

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
    return <p className="text-sm text-muted">Loading Telegram connection status…</p>;
  }

  const stage = status?.login_stage ?? "none";

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-brand">System</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Telegram Connection</h1>
        <p className="mt-1 text-sm text-muted">
          Connect your personal Telegram account via MTProto. API credentials and encrypted sessions stay strictly server-side.
        </p>
      </div>

      {!status?.configured && (
        <div className="flex items-start gap-3 rounded-2xl border border-warm/30 bg-warm-soft p-4 text-sm text-ink">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-warm" />
          <div>
            <p className="font-semibold">Server-side Telegram credentials not configured</p>
            <p className="mt-1 text-xs text-muted">
              Set <code className="font-mono text-ink">TELEGRAM_API_ID</code>,{" "}
              <code className="font-mono text-ink">TELEGRAM_API_HASH</code>, and a base64 32-byte{" "}
              <code className="font-mono text-ink">SESSION_ENCRYPTION_KEY</code> in your server{" "}
              <code className="font-mono text-ink">.env</code> file, then restart <code className="font-mono text-ink">api</code>{" "}
              and <code className="font-mono text-ink">worker</code>.
            </p>
          </div>
        </div>
      )}

      {feedback && (
        <div
          role="alert"
          className={`rounded-xl border px-4 py-3 text-sm ${
            feedback.kind === "ok"
              ? "border-ok/25 bg-ok-soft text-ok"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {status?.connected && status.account ? (
        <div className="space-y-6">
          <div className="td-card p-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-ok-soft text-ok">
                  <CheckCircle2 className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-semibold text-ink">Account Connected</h2>
                  <p className="text-xs text-muted">Encrypted session stored at rest (AES-256-GCM)</p>
                </div>
                {status.account.is_premium && (
                  <span className="rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-medium text-brand">
                    Premium
                  </span>
                )}
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRefreshLimits}
                  className="td-btn-secondary px-3 py-1.5 text-xs"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Refresh Limits
                </button>
                <button type="button" disabled={busy} onClick={handleDisconnect} className="td-btn-danger">
                  <Unplug className="h-3.5 w-3.5" />
                  Disconnect
                </button>
              </div>
            </div>

            <dl className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-line/70 bg-surface-subtle p-3.5">
                <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted">Phone</dt>
                <dd className="mt-1 font-mono text-sm font-medium text-ink">{status.account.phone_masked}</dd>
              </div>
              <div className="rounded-xl border border-line/70 bg-surface-subtle p-3.5">
                <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted">Username / ID</dt>
                <dd className="mt-1 font-mono text-sm font-medium text-ink">
                  {status.account.username ? `@${status.account.username}` : status.account.tg_user_id}
                </dd>
              </div>
              <div className="rounded-xl border border-line/70 bg-surface-subtle p-3.5">
                <dt className="text-[11px] font-semibold uppercase tracking-wide text-muted">Detected Upload Limit</dt>
                <dd className="mt-1 font-mono text-sm font-medium text-ink">
                  {formatBytes(status.account.max_upload_bytes)} / file
                </dd>
              </div>
            </dl>
          </div>
          <StorageChannelsPanel />
        </div>
      ) : (
        <div className="td-card p-6">
          {stage === "none" && (
            <form onSubmit={handleStart} className="max-w-md space-y-4">
              <h2 className="text-base font-semibold text-ink">Step 1 · Enter Phone Number</h2>
              <div>
                <label htmlFor="tg-phone" className="td-label">
                  Phone Number (E.164 format)
                </label>
                <input
                  id="tg-phone"
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+15551234567"
                  className="td-input font-mono"
                />
              </div>
              <button type="submit" disabled={busy || !status?.configured} className="td-btn-primary">
                <Send className="h-4 w-4" />
                Send Login Code
              </button>
            </form>
          )}

          {stage === "awaiting_code" && (
            <form onSubmit={handleVerifyCode} className="max-w-md space-y-4">
              <h2 className="text-base font-semibold text-ink">Step 2 · Enter Telegram Code</h2>
              <div>
                <label htmlFor="tg-code" className="td-label">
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
                  className="td-input font-mono"
                />
              </div>
              <button type="submit" disabled={busy} className="td-btn-primary">
                Verify Code
              </button>
            </form>
          )}

          {stage === "awaiting_2fa" && (
            <form onSubmit={handleVerify2FA} className="max-w-md space-y-4">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-5 w-5 text-brand" />
                <h2 className="text-base font-semibold text-ink">Step 3 · Two-Factor Authentication</h2>
              </div>
              <div>
                <label htmlFor="tg-2fa" className="td-label">
                  Telegram Cloud Password
                </label>
                <input
                  id="tg-2fa"
                  type="password"
                  required
                  value={password2fa}
                  onChange={(e) => setPassword2fa(e.target.value)}
                  placeholder="Enter your 2FA password"
                  className="td-input"
                />
              </div>
              <button type="submit" disabled={busy} className="td-btn-primary">
                Complete Connection
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
