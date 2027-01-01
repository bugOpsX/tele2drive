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
        <p className="text-xs font-semibold uppercase tracking-wider text-brand">System</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink sm:text-3xl">Settings</h1>
        <p className="mt-1 text-sm text-muted">
          Storage defaults, account security, and recent audit activity.
        </p>
      </div>

      <form onSubmit={handleSaveSettings} className="td-card p-6">
        <h2 className="text-base font-semibold text-ink">Storage & Worker Preferences</h2>
        {isLoading ? (
          <p className="mt-3 text-sm text-muted">Loading settings…</p>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="chunk-size" className="td-label">
                Split Chunk Size (MiB)
              </label>
              <select
                id="chunk-size"
                value={chunkMiB}
                onChange={(e) => setChunkMiB(Number(e.target.value))}
                className="td-input"
              >
                {CHUNK_OPTIONS_MIB.map((mb) => (
                  <option key={mb} value={mb}>
                    {mb} MiB
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="retention" className="td-label">
                Staging Retention (min)
              </label>
              <input
                id="retention"
                type="number"
                min={5}
                max={1440}
                value={retentionMinutes}
                onChange={(e) => setRetentionMinutes(Number(e.target.value))}
                className="td-input font-mono"
              />
            </div>
            <div>
              <label htmlFor="concurrency" className="td-label">
                Max Concurrent Transfers
              </label>
              <input
                id="concurrency"
                type="number"
                min={1}
                max={5}
                value={maxConcurrent}
                onChange={(e) => setMaxConcurrent(Number(e.target.value))}
                className="td-input font-mono"
              />
            </div>
          </div>
        )}
        <div className="mt-5 flex items-center gap-3">
          <button type="submit" disabled={saveSettingsMutation.isPending} className="td-btn-primary">
            Save Preferences
          </button>
          {settingsMsg && <span className="text-sm text-muted">{settingsMsg}</span>}
        </div>
      </form>

      <form onSubmit={handleChangePassword} className="td-card p-6">
        <h2 className="text-base font-semibold text-ink">Change Password</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="cur-pw" className="td-label">
              Current Password
            </label>
            <input
              id="cur-pw"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="td-input"
            />
          </div>
          <div>
            <label htmlFor="new-pw" className="td-label">
              New Password (min 12 chars)
            </label>
            <input
              id="new-pw"
              type="password"
              required
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="td-input"
            />
          </div>
        </div>
        <div className="mt-5 flex items-center gap-3">
          <button type="submit" className="td-btn-secondary border-ink/20 bg-ink text-canvas hover:bg-ink/90">
            Update Password
          </button>
          {passwordMsg && (
            <span className={`text-sm ${passwordMsg.kind === "ok" ? "text-ok" : "text-danger"}`}>
              {passwordMsg.text}
            </span>
          )}
        </div>
      </form>

      <div className="td-card overflow-hidden">
        <div className="border-b border-line px-6 py-4">
          <h2 className="text-base font-semibold text-ink">Recent Security & Activity Log</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line bg-surface-subtle/60 text-[11px] font-semibold uppercase tracking-wide text-muted">
                <th className="px-6 py-3">Action</th>
                <th className="px-4 py-3">IP</th>
                <th className="px-6 py-3 text-right">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {(auditLogs ?? []).map((entry) => (
                <tr key={entry.id} className="transition-colors hover:bg-surface-subtle/60">
                  <td className="px-6 py-3 font-mono text-xs text-ink">{entry.action}</td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">{entry.ip_address ?? "—"}</td>
                  <td className="px-6 py-3 text-right text-xs text-muted">
                    {new Date(entry.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {auditLogs && auditLogs.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-6 py-8 text-center text-xs text-muted">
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
