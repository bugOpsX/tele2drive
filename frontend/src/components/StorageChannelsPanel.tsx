import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Link2, Lock, Plus, RefreshCw, Star, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import {
  connectStorageChannel,
  createStorageChannel,
  detachChannel,
  fetchChannels,
  setDefaultChannel,
  verifyChannel,
} from "../api/channels";
import { ApiError } from "../api/client";

export function StorageChannelsPanel() {
  const queryClient = useQueryClient();
  const { data: channels, isLoading } = useQuery({
    queryKey: ["channels"],
    queryFn: fetchChannels,
  });

  const [newTitle, setNewTitle] = useState("");
  const [connectId, setConnectId] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["channels"] });
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const ch = await createStorageChannel(newTitle);
      setNewTitle("");
      setFeedback({ kind: "ok", text: `Created private channel "${ch.title}".` });
      await refresh();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not create channel." });
    } finally {
      setBusy(false);
    }
  }

  async function handleConnect(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setBusy(true);
    try {
      const ch = await connectStorageChannel(connectId);
      setConnectId("");
      setFeedback({ kind: "ok", text: `Connected private channel "${ch.title}".` });
      await refresh();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Could not connect channel." });
    } finally {
      setBusy(false);
    }
  }

  async function handleAction(fn: () => Promise<unknown>, okMsg: string) {
    setFeedback(null);
    setBusy(true);
    try {
      await fn();
      setFeedback({ kind: "ok", text: okMsg });
      await refresh();
    } catch (err) {
      setFeedback({ kind: "err", text: err instanceof ApiError ? err.message : "Operation failed." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-ink">Private Storage Channels</h2>
        <p className="mt-0.5 text-sm text-muted">
          Files are stored in a private Telegram channel. Public and read-only channels are rejected automatically.
        </p>
      </div>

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

      <div className="td-card p-5">
        {isLoading ? (
          <p className="text-sm text-muted">Loading channels…</p>
        ) : channels && channels.length > 0 ? (
          <ul className="divide-y divide-line">
            {channels.map((ch) => (
              <li key={ch.id} className="flex flex-wrap items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-ink">{ch.title}</span>
                    {ch.is_private && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-surface-subtle px-2 py-0.5 text-[11px] font-medium text-muted">
                        <Lock className="h-3 w-3" /> Private
                      </span>
                    )}
                    {ch.is_active_default && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-medium text-brand">
                        <Star className="h-3 w-3" /> Default
                      </span>
                    )}
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        ch.permission_status === "verified" ? "bg-ok-soft text-ok" : "bg-warm-soft text-warm"
                      }`}
                    >
                      <CheckCircle2 className="h-3 w-3" /> {ch.permission_status}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-xs text-muted">ID: {ch.tg_channel_id}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {!ch.is_active_default && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleAction(() => setDefaultChannel(ch.id), `"${ch.title}" set as default.`)}
                      className="td-btn-secondary px-2.5 py-1 text-xs"
                    >
                      Set Default
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleAction(() => verifyChannel(ch.id), `Re-verified "${ch.title}".`)}
                    className="td-btn-secondary px-2.5 py-1 text-xs"
                  >
                    <RefreshCw className="h-3 w-3" /> Verify
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      handleAction(
                        () => detachChannel(ch.id),
                        `Detached "${ch.title}". Messages in Telegram were not deleted.`
                      )
                    }
                    className="td-btn-danger px-2.5 py-1"
                  >
                    <Trash2 className="h-3 w-3" /> Detach
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">No storage channels connected yet. Create or connect one below.</p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <form onSubmit={handleCreate} className="td-card p-5">
          <h3 className="text-sm font-semibold text-ink">Create New Private Channel</h3>
          <div className="mt-3 flex gap-2">
            <input
              type="text"
              required
              minLength={2}
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Telegram Drive Vault"
              className="td-input flex-1"
            />
            <button type="submit" disabled={busy} className="td-btn-primary shrink-0 px-3.5">
              <Plus className="h-4 w-4" /> Create
            </button>
          </div>
        </form>

        <form onSubmit={handleConnect} className="td-card p-5">
          <h3 className="text-sm font-semibold text-ink">Connect Existing Private Channel</h3>
          <div className="mt-3 flex gap-2">
            <input
              type="text"
              required
              minLength={3}
              value={connectId}
              onChange={(e) => setConnectId(e.target.value)}
              placeholder="-1001234567890 or invite link"
              className="td-input flex-1 font-mono"
            />
            <button type="submit" disabled={busy} className="td-btn-secondary shrink-0 px-3.5">
              <Link2 className="h-4 w-4" /> Connect
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
