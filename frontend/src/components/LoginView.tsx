import React, { useState } from "react";
import { ArrowRight, Clock, Eye, Lock, ShieldCheck, Trash2 } from "lucide-react";
import { api, setStoredSession, type SessionInfo } from "../api/client";

interface LoginViewProps {
  onLoggedIn: (session: SessionInfo) => void;
  onExploreDemo: () => void;
}

export const LoginView: React.FC<LoginViewProps> = ({ onLoggedIn, onExploreDemo }) => {
  const [displayName, setDisplayName] = useState("");
  const [passphrase, setPassphrase] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!displayName.trim()) {
      setError("Please enter a username or display name to start your private session.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const session = await api.startSession(displayName.trim(), passphrase);
      setStoredSession(session);
      onLoggedIn(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start session.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto py-8 space-y-6">
      <div className="text-center space-y-2.5">
        <div className="inline-flex items-center gap-2 text-xs font-medium px-3 py-1 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
          <Lock className="w-3.5 h-3.5" />
          Ephemeral Private Workspace · 6-Hour Auto-Wipe
        </div>
        <h1 className="text-3xl font-bold tracking-tight text-white">
          Sign In to Your Private Session
        </h1>
        <p className="text-sm text-slate-400 max-w-xl mx-auto">
          Explore our pre-seeded real investigation report immediately, or start an isolated
          private workspace to bring your own free API key (BYOK), upload files, and run investigations.
        </p>
      </div>

      <div className="grid md:grid-cols-5 gap-5">
        <form
          onSubmit={handleSubmit}
          className="md:col-span-3 rounded-xl border border-slate-800 bg-slate-900/70 p-6 space-y-4"
        >
          <div className="text-sm font-semibold text-white">Start Private Session</div>

          <label className="block space-y-1.5">
            <span className="text-xs text-slate-400">Login ID / Display Name</span>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g. alex_research"
              maxLength={48}
              className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500"
            />
          </label>

          <label className="block space-y-1.5">
            <span className="text-xs text-slate-400">Passphrase (optional)</span>
            <input
              type="password"
              value={passphrase}
              onChange={(e) => setPassphrase(e.target.value)}
              placeholder="Never stored in plaintext"
              className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-indigo-500"
            />
          </label>

          {error && (
            <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-gradient-to-r from-indigo-600 to-cyan-600 hover:from-indigo-500 hover:to-cyan-500 text-white text-sm font-semibold cursor-pointer disabled:opacity-50"
          >
            {submitting ? "Creating workspace…" : "Enter Private Workspace"}
            <ArrowRight className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={onExploreDemo}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-slate-950 border border-slate-700 hover:border-indigo-500/50 text-slate-200 text-xs font-medium cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5" />
            Skip login &amp; view Example Report (0 API calls)
          </button>
        </form>

        <div className="md:col-span-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-5 space-y-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-emerald-300">
            Zero-Retention Privacy
          </div>
          <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
            <div className="flex gap-2.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>
                <strong>API Key Never Stored:</strong> Your BYOK key stays only in this tab&apos;s{" "}
                <code>sessionStorage</code> and disappears when you close the tab or wipe.
              </span>
            </div>
            <div className="flex gap-2.5">
              <Clock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <span>
                <strong>6-Hour Auto-Wipe:</strong> All investigations, uploaded docs/CSVs, and
                checkpoints are permanently purged after 6 hours of inactivity.
              </span>
            </div>
            <div className="flex gap-2.5">
              <Trash2 className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <span>
                <strong>Download Before Leaving:</strong> Use <strong>MD / JSON / HTML</strong>{" "}
                export to keep your reports before logging out &amp; wiping your workspace.
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
