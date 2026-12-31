import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Lock, Plus, RefreshCw, Star, Trash2, Link2 } from "lucide-react";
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
        <h2 className="text-lg font-semibold tracking-tight">Private Storage Channels</h2>
        <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
          Files are stored in a private Telegram channel. Public channels and read-only channels are rejected.
        </p>
      </div>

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

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        {isLoading ? (
          <p className="text-sm text-slate-500">Loading channels...</p>
        ) : channels && channels.length > 0 ? (
          <ul className="divide-y divide-slate-200 dark:divide-slate-800">
            {channels.map((ch) => (
              <li key={ch.id} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{ch.title}</span>
                    {ch.is_private && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                        <Lock className="h-3 w-3" /> Private
                      </span>
                    )}
                    {ch.is_active_default && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-800 dark:bg-sky-950/60 dark:text-sky-300">
                        <Star className="h-3 w-3" /> Default
                      </span>
                    )}
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                        ch.permission_status === "verified"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                      }`}
                    >
                      <CheckCircle2 className="h-3 w-3" /> {ch.permission_status}
                    </span>
                  </div>
                  <p className="mt-0.5 font-mono text-xs text-slate-500">ID: {ch.tg_channel_id}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {!ch.is_active_default && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleAction(() => setDefaultChannel(ch.id), `"${ch.title}" set as default.`)}
                      className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      Set Default
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleAction(() => verifyChannel(ch.id), `Re-verified "${ch.title}".`)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:hover:bg-slate-800"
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
                    className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-50 disabled:opacity-60 dark:border-red-900/60 dark:text-red-300 dark:hover:bg-red-950/30"
                  >
                    <Trash2 className="h-3 w-3" /> Detach
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No storage channels connected yet. Create or connect one below.</p>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 className="text-sm font-medium">Create New Private Channel</h3>
          <div className="mt-3 flex gap-2">
            <input
              type="text"
              required
              minLength={2}
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Telegram Drive Vault"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-60"
            >
              <Plus className="h-4 w-4" /> Create
            </button>
          </div>
        </form>

        <form
          onSubmit={handleConnect}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 className="text-sm font-medium">Connect Existing Private Channel</h3>
          <div className="mt-3 flex gap-2">
            <input
              type="text"
              required
              minLength={3}
              value={connectId}
              onChange={(e) => setConnectId(e.target.value)}
              placeholder="-1001234567890 or invite link"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={busy}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200"
            >
              <Link2 className="h-4 w-4" /> Connect
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
