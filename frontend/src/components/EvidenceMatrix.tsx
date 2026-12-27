import React, { useState } from "react";
import { AlertTriangle, ExternalLink } from "lucide-react";
import type { ClaimItem, ContradictionItem, EvidenceRecord } from "../types";

interface EvidenceMatrixProps {
  evidence: EvidenceRecord[];
  claims: ClaimItem[];
  contradictions: ContradictionItem[];
  onSelectEvidence: (ev: EvidenceRecord) => void;
}

export const EvidenceMatrix: React.FC<EvidenceMatrixProps> = ({
  evidence,
  claims,
  contradictions,
  onSelectEvidence,
}) => {
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const evMap = new Map(evidence.map((e) => [e.id, e]));

  const filtered =
    sourceFilter === "all"
      ? evidence
      : evidence.filter((e) => e.source_type === sourceFilter);

  return (
    <div className="space-y-6">
      {contradictions.length > 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-5 space-y-3">
          <div className="flex items-center gap-2 text-amber-300 font-semibold text-sm">
            <AlertTriangle className="w-4 h-4" />
            Detected Contradictions & Tensions ({contradictions.length})
          </div>
          <div className="grid gap-2.5 md:grid-cols-2">
            {contradictions.map((c, idx) => (
              <div key={idx} className="rounded-lg bg-slate-950/70 border border-slate-800 p-3.5">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-medium text-sm text-white">{c.topic}</span>
                  <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
                    {c.severity}
                  </span>
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">{c.description}</p>
                <div className="mt-2 flex gap-1.5 flex-wrap">
                  {c.evidence_ids.map((id) => {
                    const ev = evMap.get(id);
                    return (
                      <button
                        key={id}
                        onClick={() => ev && onSelectEvidence(ev)}
                        className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 cursor-pointer"
                      >
                        {id}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {claims.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-800 text-sm font-semibold text-white">
            Extracted Claims Matrix ({claims.length})
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-950/80 text-slate-400">
                <tr>
                  <th className="text-left px-4 py-2.5">ID</th>
                  <th className="text-left px-4 py-2.5">Claim</th>
                  <th className="text-left px-4 py-2.5">Status</th>
                  <th className="text-left px-4 py-2.5">Confidence</th>
                  <th className="text-left px-4 py-2.5">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {claims.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-mono text-indigo-300 align-top">{c.id}</td>
                    <td className="px-4 py-3 text-slate-200 align-top max-w-md">{c.statement}</td>
                    <td className="px-4 py-3 align-top">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                          c.status === "supported"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : c.status === "contradicted"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {c.status.replace("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300 align-top">
                      {(c.confidence * 100).toFixed(0)}%
                    </td>
                    <td className="px-4 py-3 align-top">
                      <div className="flex flex-wrap gap-1">
                        {c.supporting_evidence_ids.map((id) => {
                          const ev = evMap.get(id);
                          return (
                            <button
                              key={`s-${id}`}
                              onClick={() => ev && onSelectEvidence(ev)}
                              className="px-1.5 py-0.5 rounded font-mono text-[10px] bg-emerald-500/15 text-emerald-300 cursor-pointer"
                            >
                              +{id}
                            </button>
                          );
                        })}
                        {c.contradicting_evidence_ids.map((id) => {
                          const ev = evMap.get(id);
                          return (
                            <button
                              key={`c-${id}`}
                              onClick={() => ev && onSelectEvidence(ev)}
                              className="px-1.5 py-0.5 rounded font-mono text-[10px] bg-rose-500/15 text-rose-300 cursor-pointer"
                            >
                              −{id}
                            </button>
                          );
                        })}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between gap-3 flex-wrap">
          <div className="text-sm font-semibold text-white">
            Canonical Evidence Ledger ({filtered.length}/{evidence.length})
          </div>
          <div className="flex gap-1.5">
            {["all", "web", "academic", "local_doc", "sql"].map((src) => (
              <button
                key={src}
                onClick={() => setSourceFilter(src)}
                className={`px-2.5 py-1 rounded-md text-xs cursor-pointer transition-colors ${
                  sourceFilter === src
                    ? "bg-indigo-500/25 text-indigo-200 border border-indigo-500/40"
                    : "bg-slate-950 text-slate-400 border border-slate-800 hover:text-white"
                }`}
              >
                {src}
              </button>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-950/80 text-slate-400">
              <tr>
                <th className="text-left px-4 py-2.5">ID</th>
                <th className="text-left px-4 py-2.5">Source</th>
                <th className="text-left px-4 py-2.5">Title & Snippet</th>
                <th className="text-left px-4 py-2.5">Tier</th>
                <th className="text-left px-4 py-2.5">SQ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filtered.map((ev) => (
                <tr
                  key={ev.id}
                  onClick={() => onSelectEvidence(ev)}
                  className="hover:bg-slate-800/40 cursor-pointer"
                >
                  <td className="px-4 py-3 font-mono text-indigo-300 font-semibold align-top">
                    {ev.id}
                  </td>
                  <td className="px-4 py-3 align-top">
                    <div className="text-slate-200 font-medium">{ev.source_name}</div>
                    <div className="text-[11px] text-slate-500">{ev.source_type}</div>
                  </td>
                  <td className="px-4 py-3 align-top max-w-lg">
                    <div className="text-white font-medium flex items-center gap-1.5">
                      <span>{ev.title}</span>
                      {ev.url && <ExternalLink className="w-3 h-3 text-slate-500 shrink-0" />}
                    </div>
                    <p className="text-slate-400 mt-1 line-clamp-2">{ev.snippet}</p>
                  </td>
                  <td className="px-4 py-3 align-top text-slate-300">{ev.credibility_tier}</td>
                  <td className="px-4 py-3 align-top font-mono text-slate-400">
                    {ev.sub_question_code}
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No evidence items match this filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
