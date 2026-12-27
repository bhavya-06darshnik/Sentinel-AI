import React, { useEffect, useState } from "react";
import { BookOpen, Database, FileText, Globe, KeyRound, Loader2, Sparkles, X } from "lucide-react";
import { api, clearByokConfig, getByokConfig, setByokConfig } from "../api/client";
import type { DatasetRecord, DocumentRecord, SourceType } from "../types";

interface NewInvestigationPageProps {
  onCreated: (id: string) => void;
}

const SOURCE_OPTIONS: Array<{
  id: SourceType;
  label: string;
  desc: string;
  icon: React.ReactNode;
}> = [
  {
    id: "web",
    label: "Web Search & Scrape",
    desc: "DuckDuckGo (ddgs) + trafilatura",
    icon: <Globe className="w-4 h-4 text-cyan-400" />,
  },
  {
    id: "academic",
    label: "Academic & Knowledge",
    desc: "Wikipedia, arXiv, CrossRef, PubMed",
    icon: <BookOpen className="w-4 h-4 text-indigo-400" />,
  },
  {
    id: "local_doc",
    label: "Local Document RAG",
    desc: "Uploaded PDF, MD, TXT, CSV",
    icon: <FileText className="w-4 h-4 text-emerald-400" />,
  },
  {
    id: "sql",
    label: "SQL Data Sandbox",
    desc: "Read-only SQLite / CSV tables",
    icon: <Database className="w-4 h-4 text-amber-400" />,
  },
];

const EXAMPLE_QUESTIONS = [
  "Compare lifecycle emissions, capacity factors, and grid-balancing needs of utility-scale solar PV vs. offshore wind.",
  "How do Retrieval-Augmented Generation (RAG) and long-context LLMs compare on grounding accuracy, latency, and cost?",
  "What are the primary technical and economic bottlenecks delaying commercial green hydrogen adoption?",
];

export const NewInvestigationPage: React.FC<NewInvestigationPageProps> = ({ onCreated }) => {
  const [question, setQuestion] = useState("");
  const [sources, setSources] = useState<SourceType[]>(["web", "academic", "local_doc", "sql"]);
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [selectedDatasets, setSelectedDatasets] = useState<string[]>([]);
  const [maxIterations, setMaxIterations] = useState(2);
  const [reviewPlan, setReviewPlan] = useState(false);
  const [autoEval, setAutoEval] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const existingByok = getByokConfig();
  const [showByok, setShowByok] = useState(false);
  const [byokActive, setByokActive] = useState(Boolean(existingByok));
  const [byokKey, setByokKey] = useState(existingByok?.apiKey ?? "");
  const [byokUrl, setByokUrl] = useState(existingByok?.baseUrl ?? "https://api.groq.com/openai/v1");
  const [byokModel, setByokModel] = useState(existingByok?.model ?? "openai/gpt-oss-120b");
  const [byokFast, setByokFast] = useState(existingByok?.fastModel ?? "openai/gpt-oss-20b");

  const saveByok = () => {
    if (!byokKey.trim()) return;
    setByokConfig({
      apiKey: byokKey.trim(),
      baseUrl: byokUrl.trim(),
      model: byokModel.trim(),
      fastModel: byokFast.trim(),
    });
    setByokActive(true);
    setShowByok(false);
  };

  const removeByok = () => {
    clearByokConfig();
    setByokKey("");
    setByokActive(false);
  };

  useEffect(() => {
    api.listDocuments().then((r) => setDocs(r.items)).catch(() => {});
    api.listDatasets().then((r) => setDatasets(r.items)).catch(() => {});
  }, []);

  const toggleSource = (id: SourceType) => {
    setSources((prev) =>
      prev.includes(id) ? (prev.length > 1 ? prev.filter((s) => s !== id) : prev) : [...prev, id]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (question.trim().length < 5) {
      setError("Please enter a complex question (at least 5 characters).");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      const res = await api.createInvestigation({
        question: question.trim(),
        enabled_sources: sources,
        selected_doc_ids: selectedDocs,
        selected_dataset_ids: selectedDatasets,
        max_iterations: maxIterations,
        review_plan: reviewPlan,
        auto_eval: autoEval,
      });
      onCreated(res.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch investigation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <div className="inline-flex items-center gap-2 text-xs font-medium px-2.5 py-1 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 mb-3">
          <Sparkles className="w-3.5 h-3.5" />
          100% Open-Source · Multi-Agent Evidence Engine
        </div>
        <h1 className="text-3xl font-bold tracking-tight text-white">
          Launch a New Investigation
        </h1>
        <p className="text-slate-400 mt-2 max-w-2xl text-sm leading-relaxed">
          Ask any complex multi-hop question. Agents will decompose it into sub-questions, gather
          evidence from free web, academic, local RAG, and SQL sources, detect contradictions, and
          synthesize a traceable report with inline citations.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <label className="block text-xs font-semibold uppercase tracking-wider text-slate-400">
            Investigation Question
          </label>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={4}
            placeholder="Ask a complex question that requires gathering and cross-checking evidence from multiple sources…"
            className="w-full rounded-lg bg-slate-950 border border-slate-700 px-4 py-3 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-indigo-500 resize-y"
          />
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_QUESTIONS.map((q, i) => (
              <button
                key={i}
                type="button"
                onClick={() => setQuestion(q)}
                className="text-left text-[11px] px-2.5 py-1 rounded-md bg-slate-950 border border-slate-800 text-slate-400 hover:text-indigo-200 hover:border-indigo-500/40 cursor-pointer transition-colors"
              >
                Example {i + 1}: {q.slice(0, 62)}…
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Evidence Sources
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {SOURCE_OPTIONS.map((opt) => {
              const active = sources.includes(opt.id);
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => toggleSource(opt.id)}
                  className={`text-left rounded-xl p-3.5 border transition-all cursor-pointer ${
                    active
                      ? "bg-indigo-500/10 border-indigo-500/50 text-white"
                      : "bg-slate-950/70 border-slate-800 text-slate-500 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center gap-2 mb-1.5">
                    {opt.icon}
                    <span className="text-sm font-medium">{opt.label}</span>
                  </div>
                  <div className="text-[11px] text-slate-400">{opt.desc}</div>
                </button>
              );
            })}
          </div>

          {(docs.length > 0 || datasets.length > 0) && (
            <div className="grid md:grid-cols-2 gap-4 pt-2 border-t border-slate-800/80">
              {docs.length > 0 && (
                <div>
                  <div className="text-[11px] font-medium text-slate-400 mb-2">
                    Restrict Local RAG Documents (optional — defaults to all)
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {docs.map((d) => {
                      const sel = selectedDocs.includes(d.id);
                      return (
                        <button
                          key={d.id}
                          type="button"
                          onClick={() =>
                            setSelectedDocs((prev) =>
                              sel ? prev.filter((x) => x !== d.id) : [...prev, d.id]
                            )
                          }
                          className={`text-[11px] px-2 py-1 rounded border cursor-pointer ${
                            sel
                              ? "bg-emerald-500/20 border-emerald-500/40 text-emerald-200"
                              : "bg-slate-950 border-slate-800 text-slate-400"
                          }`}
                        >
                          {d.filename}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              {datasets.length > 0 && (
                <div>
                  <div className="text-[11px] font-medium text-slate-400 mb-2">
                    Restrict SQL Datasets (optional — defaults to all)
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {datasets.map((ds) => {
                      const sel = selectedDatasets.includes(ds.id);
                      return (
                        <button
                          key={ds.id}
                          type="button"
                          onClick={() =>
                            setSelectedDatasets((prev) =>
                              sel ? prev.filter((x) => x !== ds.id) : [...prev, ds.id]
                            )
                          }
                          className={`text-[11px] px-2 py-1 rounded border cursor-pointer ${
                            sel
                              ? "bg-amber-500/20 border-amber-500/40 text-amber-200"
                              : "bg-slate-950 border-slate-800 text-slate-400"
                          }`}
                        >
                          {ds.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <button
              type="button"
              onClick={() => setShowByok((v) => !v)}
              className="inline-flex items-center gap-2 text-xs font-medium text-indigo-300 hover:text-indigo-200 cursor-pointer"
            >
              <KeyRound className="w-3.5 h-3.5" />
              {byokActive
                ? "Using your own API key (session only) — Edit"
                : "Bring Your Own Free API Key (optional — Groq / OpenRouter)"}
            </button>
            {byokActive && (
              <button
                type="button"
                onClick={removeByok}
                className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-rose-300 cursor-pointer"
              >
                <X className="w-3 h-3" /> Clear key
              </button>
            )}
          </div>
          {showByok && (
            <div className="grid md:grid-cols-2 gap-3 pt-2 border-t border-slate-800">
              <input
                type="password"
                value={byokKey}
                onChange={(e) => setByokKey(e.target.value)}
                placeholder="Paste Groq / OpenRouter API key (stored in sessionStorage only)"
                className="rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
              />
              <input
                value={byokUrl}
                onChange={(e) => setByokUrl(e.target.value)}
                placeholder="https://api.groq.com/openai/v1"
                className="rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
              />
              <input
                value={byokModel}
                onChange={(e) => setByokModel(e.target.value)}
                placeholder="Primary model (e.g. openai/gpt-oss-120b)"
                className="rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
              />
              <div className="flex gap-2">
                <input
                  value={byokFast}
                  onChange={(e) => setByokFast(e.target.value)}
                  placeholder="Fast / judge model"
                  className="flex-1 rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs font-mono text-white"
                />
                <button
                  type="button"
                  onClick={saveByok}
                  className="px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white cursor-pointer"
                >
                  Apply
                </button>
              </div>
              <p className="md:col-span-2 text-[11px] text-slate-500">
                Your key is kept only in this browser tab&apos;s sessionStorage and forwarded per-request via header — never stored in the server database.
              </p>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 flex flex-wrap items-center justify-between gap-6">
          <div className="flex flex-wrap items-center gap-6">
            <label className="flex items-center gap-3 text-xs text-slate-300">
              <span>Max Research Rounds:</span>
              <input
                type="range"
                min={1}
                max={3}
                value={maxIterations}
                onChange={(e) => setMaxIterations(Number(e.target.value))}
                className="accent-indigo-500"
              />
              <span className="font-mono text-indigo-300 w-4">{maxIterations}</span>
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={reviewPlan}
                onChange={(e) => setReviewPlan(e.target.checked)}
                className="rounded accent-indigo-500"
              />
              Review plan before gathering (HITL)
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={autoEval}
                onChange={(e) => setAutoEval(e.target.checked)}
                className="rounded accent-indigo-500"
              />
              Auto-run DeepEval when finished
            </label>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-lg bg-gradient-to-r from-indigo-600 to-cyan-600 hover:from-indigo-500 hover:to-cyan-500 text-white text-sm font-semibold shadow-lg shadow-indigo-500/20 cursor-pointer disabled:opacity-50"
          >
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            {submitting ? "Launching…" : "Start Investigation"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}
      </form>
    </div>
  );
};
