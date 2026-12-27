import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import type { EvalRun } from "../types";

export const EvaluationsPage: React.FC<{ onOpenInvestigation: (id: string) => void }> = ({
  onOpenInvestigation,
}) => {
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [averages, setAverages] = useState<Record<string, number>>({});

  useEffect(() => {
    api.listEvals().then((res) => {
      setRuns(res.items);
      setAverages(res.averages);
    }).catch(() => {});
  }, []);

  const chartData = Object.entries(averages).map(([name, score]) => ({
    name,
    score: Math.round(score * 100),
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">DeepEval Hub</h1>
        <p className="text-sm text-slate-400 mt-1">
          Cross-investigation quality metrics evaluated locally via your open-source judge model.
        </p>
      </div>

      {chartData.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-sm font-semibold text-white mb-4">Average Metric Scores (%)</div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    border: "1px solid #334155",
                    borderRadius: "8px",
                    color: "#f8fafc",
                  }}
                />
                <Bar dataKey="score" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-800 text-sm font-semibold text-white">
          Evaluation Runs ({runs.length})
        </div>
        {runs.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No DeepEval runs yet. Open any completed investigation and click “Run DeepEval”.
          </div>
        ) : (
          <div className="divide-y divide-slate-800/70">
            {runs.map((r) => (
              <div
                key={r.id}
                onClick={() => r.investigation_id && onOpenInvestigation(r.investigation_id)}
                className="px-5 py-4 flex items-center justify-between gap-4 hover:bg-slate-800/30 cursor-pointer"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-white truncate">
                    {r.question || r.investigation_id}
                  </div>
                  <div className="text-xs text-slate-400 mt-1 flex items-center gap-3 flex-wrap">
                    <span className="font-mono text-indigo-300">{r.judge_model}</span>
                    <span>{r.provider}</span>
                    <span>{(r.duration_ms / 1000).toFixed(1)}s</span>
                    <span className="text-slate-500">{new Date(r.created_at).toLocaleString()}</span>
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <div className="font-mono text-lg font-bold text-white">
                    {r.overall_score !== null ? `${Math.round(r.overall_score * 100)}%` : "—"}
                  </div>
                  <div className="text-[11px] text-slate-500">{r.status}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
