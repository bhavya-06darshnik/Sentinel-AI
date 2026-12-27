import React from "react";
import { CheckCircle2, Loader2, Play, ShieldAlert, XCircle } from "lucide-react";
import type { AuditResult, EvalRun, SpanRecord } from "../types";

interface EvalScorecardProps {
  audit: AuditResult | null;
  evalRun: EvalRun | null;
  spans: SpanRecord[];
  runningEval: boolean;
  canRunEval: boolean;
  onRunEval: () => void;
}

export const EvalScorecard: React.FC<EvalScorecardProps> = ({
  audit,
  evalRun,
  spans,
  runningEval,
  canRunEval,
  onRunEval,
}) => {
  return (
    <div className="space-y-6">
      {audit && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h3 className="text-sm font-semibold text-white">
                Deterministic Citation Audit
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Verifies every inline [E-xxx] tag against the canonical Evidence Ledger.
              </p>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full ${
                audit.passed
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
              }`}
            >
              {audit.passed ? <CheckCircle2 className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
              {audit.passed ? "Audit Passed" : "Review Warnings"}
            </span>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Stat label="Cited Evidence" value={`${audit.cited_evidence_ids.length}/${audit.total_evidence}`} />
            <Stat label="Broken IDs" value={String(audit.broken_citation_ids.length)} warn={audit.broken_citation_ids.length > 0} />
            <Stat label="Citation Coverage" value={`${(audit.citation_coverage * 100).toFixed(0)}%`} />
            <Stat label="Source Diversity" value={`${(audit.diversity_score * 100).toFixed(0)}%`} />
          </div>

          {audit.warnings.length > 0 && (
            <ul className="space-y-1 text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg p-3">
              {audit.warnings.map((w, i) => (
                <li key={i}>• {w}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h3 className="text-sm font-semibold text-white">DeepEval Quality Assessment</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Evaluated locally using your open-source judge model (Faithfulness, Relevancy, Citation Traceability, Contradiction Handling).
            </p>
          </div>
          <button
            onClick={onRunEval}
            disabled={!canRunEval || runningEval}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium cursor-pointer disabled:opacity-50"
          >
            {runningEval ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {runningEval ? "Running DeepEval…" : evalRun ? "Re-run DeepEval" : "Run DeepEval"}
          </button>
        </div>

        {evalRun ? (
          <div className="space-y-4">
            <div className="flex items-center gap-4 text-xs text-slate-400 flex-wrap">
              <span>
                Overall:{" "}
                <strong className="text-white font-mono">
                  {evalRun.overall_score !== null ? `${(evalRun.overall_score * 100).toFixed(0)}%` : "N/A"}
                </strong>
              </span>
              <span>Judge: <code className="text-indigo-300">{evalRun.judge_model}</code></span>
              <span>Provider: <code>{evalRun.provider}</code></span>
              <span>Duration: <code>{(evalRun.duration_ms / 1000).toFixed(1)}s</code></span>
            </div>
            {evalRun.error && (
              <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-lg p-3">
                {evalRun.error}
              </div>
            )}
            <div className="grid gap-3 md:grid-cols-2">
              {evalRun.metrics.map((m) => (
                <div key={m.metric_name} className="rounded-lg bg-slate-950/80 border border-slate-800 p-4 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-white">{m.metric_name}</span>
                    <span className="inline-flex items-center gap-1 text-xs font-mono">
                      {m.passed ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                      ) : (
                        <XCircle className="w-3.5 h-3.5 text-rose-400" />
                      )}
                      <span className={m.passed ? "text-emerald-300" : "text-rose-300"}>
                        {(m.score * 100).toFixed(0)}%
                      </span>
                    </span>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${m.passed ? "bg-emerald-500" : "bg-rose-500"}`}
                      style={{ width: `${Math.min(100, Math.max(0, m.score * 100))}%` }}
                    />
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">{m.reason || "No rationale returned."}</p>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="text-center py-6 text-xs text-slate-500">
            No DeepEval run recorded for this investigation yet. Click “Run DeepEval” once the report completes.
          </div>
        )}
      </div>

      {spans.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-800 text-sm font-semibold text-white">
            Captured Trajectory Spans ({spans.length})
          </div>
          <div className="max-h-80 overflow-y-auto divide-y divide-slate-800/70 font-mono text-xs">
            {spans.map((s) => (
              <div key={s.id} className="px-4 py-2.5 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 mr-2">
                    {s.span_type}
                  </span>
                  <span className="text-slate-200">{s.span_name}</span>
                </div>
                <span className="text-slate-500 shrink-0">{s.latency_ms} ms</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

const Stat: React.FC<{ label: string; value: string; warn?: boolean }> = ({ label, value, warn }) => (
  <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
    <div className="text-[11px] text-slate-400">{label}</div>
    <div className={`text-lg font-semibold font-mono mt-0.5 ${warn ? "text-rose-400" : "text-white"}`}>
      {value}
    </div>
  </div>
);
