import React, { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { InvestigationSummary } from "../types";

interface HistoryPageProps {
  onOpen: (id: string) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ onOpen }) => {
  const [items, setItems] = useState<InvestigationSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const refresh = async () => {
    setLoading(true);
    try {
      const res = await api.listInvestigations();
      setItems(res.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const handleDelete = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    await api.deleteInvestigation(id);
    await refresh();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Investigations</h1>
        <p className="text-sm text-slate-400 mt-1">
          All past and active runs persisted locally in SQLite with full provenance bundles.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-400">Loading investigations…</div>
        ) : items.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No investigations yet. Start one from the New Investigation page.
          </div>
        ) : (
          <div className="divide-y divide-slate-800/80">
            {items.map((item) => (
              <div
                key={item.id}
                onClick={() => onOpen(item.id)}
                className="px-5 py-4 flex items-center justify-between gap-4 hover:bg-slate-800/40 cursor-pointer transition-colors"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-white truncate">{item.question}</div>
                  <div className="flex items-center gap-3 mt-1 text-xs text-slate-400 flex-wrap">
                    <span className="font-mono text-slate-500">{item.id}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                        item.status === "completed"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : item.status === "running"
                          ? "bg-indigo-500/15 text-indigo-300"
                          : item.status === "awaiting_plan_review"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {item.status.replace(/_/g, " ")}
                    </span>
                    <span>{item.evidence_count} evidence</span>
                    <span>{item.claim_count} claims</span>
                    {item.latest_eval_score !== null && (
                      <span className="text-indigo-300 font-mono">
                        DeepEval {(item.latest_eval_score * 100).toFixed(0)}%
                      </span>
                    )}
                    <span className="text-slate-500">
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  </div>
                </div>
                <button
                  onClick={(e) => handleDelete(e, item.id)}
                  className="p-2 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                  title="Delete investigation"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
