import React, { useEffect, useState } from "react";
import { RefreshCw, Save, Terminal, Wifi, WifiOff } from "lucide-react";
import { api } from "../api/client";
import type { HealthResponse, RuntimeSettings } from "../types";

interface SettingsPageProps {
  health: HealthResponse | null;
  onRefreshHealth: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({ health, onRefreshHealth }) => {
  const [form, setForm] = useState<RuntimeSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");

  useEffect(() => {
    api.getSettings().then(setForm).catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setSavedMsg("");
    try {
      const updated = await api.updateSettings(form);
      setForm(updated);
      setSavedMsg("Settings saved to data/runtime_settings.json.");
      onRefreshHealth();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Settings & System Health</h1>
          <p className="text-sm text-slate-400 mt-1">
            Configure your open-source LLM backend (local Ollama or free OpenAI-compatible API).
          </p>
        </div>
        <button
          onClick={onRefreshHealth}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 hover:border-indigo-500/50 text-xs text-slate-200 cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Re-check Health
        </button>
      </div>

      {health && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center gap-2.5">
            {health.llm_reachable ? (
              <Wifi className="w-5 h-5 text-emerald-400" />
            ) : (
              <WifiOff className="w-5 h-5 text-amber-400" />
            )}
            <div>
              <div className="text-sm font-semibold text-white">{health.llm_detail}</div>
              <div className="text-xs text-slate-400">
                Active RAG backend: <code className="text-indigo-300">{health.rag_backend}</code>
              </div>
            </div>
          </div>

          {health.installed_models.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {health.installed_models.map((m) => (
                <span key={m} className="font-mono text-[11px] px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-300">
                  {m}
                </span>
              ))}
            </div>
          )}

          {health.recommended_pulls.length > 0 && (
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3.5 space-y-1.5">
              <div className="flex items-center gap-1.5 text-xs text-amber-300 font-medium">
                <Terminal className="w-3.5 h-3.5" /> Suggested Ollama Commands
              </div>
              {health.recommended_pulls.map((cmd) => (
                <pre key={cmd} className="text-xs font-mono text-cyan-300">{cmd}</pre>
              ))}
            </div>
          )}
        </div>
      )}

      {form && (
        <form onSubmit={handleSave} className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="grid md:grid-cols-2 gap-4">
            <Field label="LLM Provider">
              <select
                value={form.llm_provider}
                onChange={(e) => setForm({ ...form, llm_provider: e.target.value as RuntimeSettings["llm_provider"] })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-white"
              >
                <option value="ollama">Local Ollama (100% offline)</option>
                <option value="openai_compatible">OpenAI-compatible (Groq / OpenRouter :free / vLLM)</option>
              </select>
            </Field>

            <Field label="Ollama Base URL">
              <input
                value={form.ollama_base_url}
                onChange={(e) => setForm({ ...form, ollama_base_url: e.target.value })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="OpenAI-Compatible Base URL (optional)">
              <input
                value={form.openai_base_url}
                onChange={(e) => setForm({ ...form, openai_base_url: e.target.value })}
                placeholder="https://api.groq.com/openai/v1"
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="Investigator Model (Planner / Analyst / Synthesizer)">
              <input
                value={form.investigator_model}
                onChange={(e) => setForm({ ...form, investigator_model: e.target.value })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="Fast Model (Follow-up / SQL drafting)">
              <input
                value={form.fast_model}
                onChange={(e) => setForm({ ...form, fast_model: e.target.value })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="DeepEval Judge Model">
              <input
                value={form.judge_model}
                onChange={(e) => setForm({ ...form, judge_model: e.target.value })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="Embedding Model (Ollama)">
              <input
                value={form.embedding_model}
                onChange={(e) => setForm({ ...form, embedding_model: e.target.value })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>

            <Field label="Max Results Per Source">
              <input
                type="number"
                min={1}
                max={12}
                value={form.max_results_per_source}
                onChange={(e) => setForm({ ...form, max_results_per_source: Number(e.target.value) })}
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-sm font-mono text-white"
              />
            </Field>
          </div>

          <div className="flex items-center justify-between pt-2">
            <span className="text-xs text-emerald-300">{savedMsg}</span>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium cursor-pointer disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving…" : "Save Settings"}
            </button>
          </div>
          <p className="text-[11px] text-slate-500">
            API keys (for optional free cloud endpoints) must be set via <code>OPENAI_API_KEY</code> in <code>.env</code> — never stored in browser settings.
          </p>
        </form>
      )}
    </div>
  );
};

const Field: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <label className="block space-y-1.5">
    <span className="text-xs font-medium text-slate-400">{label}</span>
    {children}
  </label>
);
