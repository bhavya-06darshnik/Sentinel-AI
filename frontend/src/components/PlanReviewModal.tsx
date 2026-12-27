import React, { useState } from "react";
import { Check, Plus, Trash2 } from "lucide-react";
import type { InvestigationPlan, SourceType, SubQuestionPlan } from "../types";

const ALL_SOURCES: SourceType[] = ["web", "academic", "local_doc", "sql"];

interface PlanReviewModalProps {
  plan: InvestigationPlan;
  onApprove: (edited: InvestigationPlan) => void;
  submitting: boolean;
}

export const PlanReviewModal: React.FC<PlanReviewModalProps> = ({
  plan,
  onApprove,
  submitting,
}) => {
  const [subQuestions, setSubQuestions] = useState<SubQuestionPlan[]>(
    plan.sub_questions.length
      ? plan.sub_questions
      : [
          {
            code: "SQ-1",
            question: plan.core_question,
            hypothesis: "",
            target_sources: ["web", "academic"],
            search_queries: [plan.core_question],
          },
        ]
  );

  const updateSQ = (idx: number, patch: Partial<SubQuestionPlan>) => {
    setSubQuestions((prev) => prev.map((sq, i) => (i === idx ? { ...sq, ...patch } : sq)));
  };

  const toggleSource = (idx: number, source: SourceType) => {
    const cur = subQuestions[idx].target_sources;
    const next = cur.includes(source) ? cur.filter((s) => s !== source) : [...cur, source];
    if (next.length > 0) updateSQ(idx, { target_sources: next });
  };

  const addSQ = () => {
    setSubQuestions((prev) => [
      ...prev,
      {
        code: `SQ-${prev.length + 1}`,
        question: "",
        hypothesis: "",
        target_sources: ["web", "academic"],
        search_queries: [],
      },
    ]);
  };

  const handleSubmit = () => {
    const cleaned = subQuestions
      .filter((sq) => sq.question.trim())
      .map((sq, idx) => ({
        ...sq,
        code: `SQ-${idx + 1}`,
        search_queries: sq.search_queries.length ? sq.search_queries : [sq.question],
      }));
    onApprove({ ...plan, sub_questions: cleaned });
  };

  return (
    <div className="rounded-xl border border-amber-500/40 bg-amber-500/5 p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <span className="inline-block text-[11px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 mb-2">
            Human-in-the-Loop Checkpoint
          </span>
          <h3 className="text-lg font-semibold text-white">Review Investigation Plan</h3>
          <p className="text-sm text-slate-400 mt-1">
            Edit, remove, or add sub-questions and target sources before agents begin evidence gathering.
          </p>
        </div>
        <button
          onClick={handleSubmit}
          disabled={submitting}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium transition-colors cursor-pointer disabled:opacity-50"
        >
          <Check className="w-4 h-4" />
          {submitting ? "Resuming…" : "Approve & Gather Evidence"}
        </button>
      </div>

      <div className="space-y-3">
        {subQuestions.map((sq, idx) => (
          <div key={idx} className="rounded-lg border border-slate-800 bg-slate-900/90 p-3.5 space-y-2.5">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                SQ-{idx + 1}
              </span>
              <input
                value={sq.question}
                onChange={(e) => updateSQ(idx, { question: e.target.value })}
                placeholder="Sub-question…"
                className="flex-1 bg-slate-950 border border-slate-700 rounded-md px-2.5 py-1.5 text-sm text-white focus:outline-none focus:border-indigo-500"
              />
              {subQuestions.length > 1 && (
                <button
                  onClick={() => setSubQuestions((prev) => prev.filter((_, i) => i !== idx))}
                  className="p-1.5 text-slate-500 hover:text-rose-400 cursor-pointer"
                  title="Remove sub-question"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
            <input
              value={sq.hypothesis}
              onChange={(e) => updateSQ(idx, { hypothesis: e.target.value })}
              placeholder="Initial hypothesis (optional)…"
              className="w-full bg-slate-950 border border-slate-800 rounded-md px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none focus:border-indigo-500"
            />
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-[11px] text-slate-500 mr-1">Sources:</span>
              {ALL_SOURCES.map((src) => {
                const active = sq.target_sources.includes(src);
                return (
                  <button
                    key={src}
                    type="button"
                    onClick={() => toggleSource(idx, src)}
                    className={`text-[11px] px-2 py-0.5 rounded border cursor-pointer transition-colors ${
                      active
                        ? "bg-indigo-500/20 border-indigo-400/50 text-indigo-200"
                        : "bg-slate-950 border-slate-800 text-slate-500 hover:text-slate-300"
                    }`}
                  >
                    {src}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <button
        onClick={addSQ}
        className="inline-flex items-center gap-1.5 text-xs text-indigo-300 hover:text-indigo-200 cursor-pointer"
      >
        <Plus className="w-3.5 h-3.5" />
        Add sub-question
      </button>
    </div>
  );
};
