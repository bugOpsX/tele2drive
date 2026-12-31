import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useState } from "react";
import { changePassword, fetchAuditLogs, fetchSettings, updateSettings } from "../api/auth";
import { ApiError } from "../api/client";

const CHUNK_OPTIONS_MIB = [64, 128, 256, 512, 1024, 1900];

export function SettingsPage() {
  const queryClient = useQueryClient();
  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: fetchSettings,
  });
  const { data: auditLogs } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => fetchAuditLogs(20),
  });

  const [chunkMiB, setChunkMiB] = useState(512);
  const [retentionMinutes, setRetentionMinutes] = useState(60);
  const [maxConcurrent, setMaxConcurrent] = useState(2);
  const [settingsMsg, setSettingsMsg] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordMsg, setPasswordMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    if (settings) {
      setChunkMiB(Math.round(settings.preferred_chunk_bytes / (1024 * 1024)));
      setRetentionMinutes(settings.staging_retention_minutes);
      setMaxConcurrent(settings.max_concurrent_transfers);
    }
  }, [settings]);

  const saveSettingsMutation = useMutation({
    mutationFn: updateSettings,
    onSuccess: () => {
      setSettingsMsg("Settings saved.");
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      queryClient.invalidateQueries({ queryKey: ["audit-logs"] });
    },
    onError: (err) => {
      setSettingsMsg(err instanceof ApiError ? err.message : "Failed to save settings.");
    },
  });

  function handleSaveSettings(e: FormEvent) {
    e.preventDefault();
    setSettingsMsg(null);
    saveSettingsMutation.mutate({
      preferred_chunk_bytes: chunkMiB * 1024 * 1024,
      staging_retention_minutes: retentionMinutes,
      max_concurrent_transfers: maxConcurrent,
    });
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setPasswordMsg(null);
    if (newPassword.length < 12) {
      setPasswordMsg({ kind: "err", text: "New password must be at least 12 characters." });
      return;
    }
    try {
      const res = await changePassword(currentPassword, newPassword);
      setPasswordMsg({ kind: "ok", text: res.message });
      setCurrentPassword("");
      setNewPassword("");
      queryClient.invalidateQueries({ queryKey: ["audit-logs"] });
    } catch (err) {
      setPasswordMsg({
        kind: "err",
        text: err instanceof ApiError ? err.message : "Failed to update password.",
      });
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Storage defaults, account security, and recent audit activity.
        </p>
      </div>

      <form
        onSubmit={handleSaveSettings}
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 className="text-base font-medium">Storage & Worker Preferences</h2>
        {isLoading ? (
          <p className="mt-3 text-sm text-slate-500">Loading settings...</p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="chunk-size" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                Telegram Split Chunk Size (MiB)
              </label>
              <select
                id="chunk-size"
                value={chunkMiB}
                onChange={(e) => setChunkMiB(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {CHUNK_OPTIONS_MIB.map((mb) => (
                  <option key={mb} value={mb}>
                    {mb} MiB
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="retention" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                Staging Retention (minutes)
              </label>
              <input
                id="retention"
                type="number"
                min={5}
                max={1440}
                value={retentionMinutes}
                onChange={(e) => setRetentionMinutes(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label htmlFor="concurrency" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
                Max Concurrent Transfers
              </label>
              <input
                id="concurrency"
                type="number"
                min={1}
                max={5}
                value={maxConcurrent}
                onChange={(e) => setMaxConcurrent(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>
        )}
        <div className="mt-4 flex items-center gap-3">
          <button
            type="submit"
            disabled={saveSettingsMutation.isPending}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60"
          >
            Save Preferences
          </button>
          {settingsMsg && <span className="text-sm text-slate-600 dark:text-slate-300">{settingsMsg}</span>}
        </div>
      </form>

      <form
        onSubmit={handleChangePassword}
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 className="text-base font-medium">Change Password</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="cur-pw" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
              Current Password
            </label>
            <input
              id="cur-pw"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label htmlFor="new-pw" className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">
              New Password (min 12 chars)
            </label>
            <input
              id="new-pw"
              type="password"
              required
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200"
          >
            Update Password
          </button>
          {passwordMsg && (
            <span
              className={`text-sm ${
                passwordMsg.kind === "ok"
                  ? "text-emerald-700 dark:text-emerald-400"
                  : "text-red-700 dark:text-red-400"
              }`}
            >
              {passwordMsg.text}
            </span>
          )}
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-base font-medium">Recent Security & Activity Log</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-4">Action</th>
                <th className="py-2 pr-4">IP</th>
                <th className="py-2">Time</th>
              </tr>
            </thead>
            <tbody>
              {(auditLogs ?? []).map((entry) => (
                <tr key={entry.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                  <td className="py-2 pr-4 font-mono text-xs">{entry.action}</td>
                  <td className="py-2 pr-4 text-xs text-slate-500">{entry.ip_address ?? "—"}</td>
                  <td className="py-2 text-xs text-slate-500">{new Date(entry.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {auditLogs && auditLogs.length === 0 && (
                <tr>
                  <td colSpan={3} className="py-4 text-center text-xs text-slate-500">
                    No activity recorded yet.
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
