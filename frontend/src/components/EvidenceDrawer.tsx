import React from "react";
import { ExternalLink, Hash, Shield, X } from "lucide-react";
import type { EvidenceRecord } from "../types";

interface EvidenceDrawerProps {
  evidence: EvidenceRecord | null;
  onClose: () => void;
}

export const EvidenceDrawer: React.FC<EvidenceDrawerProps> = ({ evidence, onClose }) => {
  if (!evidence) return null;

  const tierColor =
    evidence.credibility_tier === "high"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
      : evidence.credibility_tier === "dataset"
      ? "bg-cyan-500/15 text-cyan-300 border-cyan-500/30"
      : evidence.credibility_tier === "medium"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
      : "bg-rose-500/15 text-rose-300 border-rose-500/30";

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-[2px]">
      <div className="w-full max-w-lg bg-slate-950 border-l border-slate-800 h-full overflow-y-auto p-6 shadow-2xl space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/40">
                {evidence.id}
              </span>
              <span className={`text-[11px] px-2 py-0.5 rounded border ${tierColor}`}>
                tier: {evidence.credibility_tier}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                {evidence.source_type}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">
                {evidence.sub_question_code}
              </span>
            </div>
            <h3 className="text-base font-semibold text-white mt-3">{evidence.title}</h3>
            <p className="text-xs text-slate-400 mt-1">{evidence.source_name}</p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {evidence.url && (
          <a
            href={evidence.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-xs text-indigo-300 hover:border-indigo-500/50 break-all"
          >
            <ExternalLink className="w-3.5 h-3.5 shrink-0" />
            {evidence.url}
          </a>
        )}

        <div>
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
            Retrieved Excerpt
          </div>
          <div className="rounded-lg bg-slate-900 border border-slate-800 p-4 text-sm text-slate-200 leading-relaxed whitespace-pre-wrap">
            {evidence.full_excerpt || evidence.snippet}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 text-xs">
          <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
            <div className="flex items-center gap-1.5 text-slate-400 mb-1">
              <Hash className="w-3.5 h-3.5" /> Provenance Hash
            </div>
            <div className="font-mono text-slate-200">{evidence.content_hash}</div>
          </div>
          <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
            <div className="flex items-center gap-1.5 text-slate-400 mb-1">
              <Shield className="w-3.5 h-3.5" /> Relevance Score
            </div>
            <div className="font-mono text-slate-200">{(evidence.relevance_score * 100).toFixed(0)}%</div>
          </div>
        </div>

        <div className="text-[11px] text-slate-500">
          Retrieved: {new Date(evidence.retrieved_at).toLocaleString()}
        </div>

        {Object.keys(evidence.metadata || {}).length > 0 && (
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Source Metadata
            </div>
            <pre className="rounded-lg bg-slate-900 border border-slate-800 p-3 text-[11px] text-slate-300 overflow-x-auto">
              {JSON.stringify(evidence.metadata, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
};
