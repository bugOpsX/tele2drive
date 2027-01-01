import { HardDrive, Lock } from "lucide-react";
import { FormEvent, useState } from "react";
import { loginOwner, setupOwner } from "../api/auth";
import { ApiError } from "../api/client";

interface AuthPageProps {
  mode: "setup" | "login";
  onSuccess: () => void;
}

export function AuthPage({ mode, onSuccess }: AuthPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const isSetup = mode === "setup";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    if (isSetup) {
      if (password.length < 12) {
        setError("Password must be at least 12 characters long.");
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
    }

    setSubmitting(true);
    try {
      if (isSetup) {
        await setupOwner(email, password);
      } else {
        await loginOwner(email, password);
      }
      onSuccess();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-md">
        <div className="td-card p-8 shadow-pop">
          <div className="mb-7 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand text-brand-fg shadow-card">
              <HardDrive className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-ink">Telegram Drive</h1>
              <p className="text-xs text-muted">
                {isSetup ? "Initialize your private owner account" : "Sign in to your personal cloud vault"}
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="email" className="td-label">
                Email
              </label>
              <input
                id="email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="td-input"
                placeholder="owner@example.com"
              />
            </div>

            <div>
              <label htmlFor="password" className="td-label">
                Password
              </label>
              <input
                id="password"
                type="password"
                required
                autoComplete={isSetup ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="td-input"
                placeholder={isSetup ? "Minimum 12 characters" : "Enter your password"}
              />
            </div>

            {isSetup && (
              <div>
                <label htmlFor="confirm-password" className="td-label">
                  Confirm Password
                </label>
                <input
                  id="confirm-password"
                  type="password"
                  required
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="td-input"
                  placeholder="Re-enter password"
                />
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-danger/25 bg-danger-soft px-3.5 py-2.5 text-sm text-danger"
              >
                {error}
              </div>
            )}

            <button type="submit" disabled={submitting} className="td-btn-primary mt-2 w-full py-2.5">
              <Lock className="h-4 w-4" />
              {submitting ? "Please wait…" : isSetup ? "Create Owner Account" : "Sign In"}
            </button>
          </form>
        </div>
        <p className="mt-4 text-center text-xs text-muted">
          Self-hosted · End-to-end SHA-256 verified · Encrypted Telegram sessions
        </p>
      </div>
    </div>
  );
}
