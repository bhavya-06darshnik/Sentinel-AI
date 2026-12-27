import React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Loader2,
  Search,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import type { InvestigationStatus, TraceEvent } from "../types";

const STAGES = [
  { id: "intake_planner", label: "Plan" },
  { id: "human_review", label: "Review" },
  { id: "evidence_gatherer", label: "Gather" },
  { id: "evidence_normalizer", label: "Index" },
  { id: "investigator_analyst", label: "Analyze" },
  { id: "followup_planner", label: "Loop" },
  { id: "report_synthesizer", label: "Synthesize" },
  { id: "citation_auditor", label: "Audit" },
];

interface LivePipelineProps {
  status: InvestigationStatus;
  events: TraceEvent[];
}

export const LivePipeline: React.FC<LivePipelineProps> = ({ status, events }) => {
  const seenNodes = new Set(events.map((e) => e.node));
  const finishedNodes = new Set(
    events.filter((e) => e.event_type === "node_end" || e.event_type === "evidence_added").map((e) => e.node)
  );
  const lastEvent = events[events.length - 1];
  const activeNode =
    status === "running" || status === "awaiting_plan_review" ? lastEvent?.node : undefined;

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
          LangGraph Execution Pipeline
        </div>
        <div className="grid grid-cols-4 md:grid-cols-8 gap-2">
          {STAGES.map((stage) => {
            const isDone = finishedNodes.has(stage.id) && activeNode !== stage.id;
            const isActive = activeNode === stage.id && status !== "completed";
            const isVisited = seenNodes.has(stage.id);
            return (
              <div
                key={stage.id}
                className={`rounded-lg px-2.5 py-2 border text-center transition-all ${
                  isActive
                    ? "bg-indigo-500/20 border-indigo-400 text-indigo-200"
                    : isDone
                    ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                    : isVisited
                    ? "bg-slate-800/80 border-slate-700 text-slate-300"
                    : "bg-slate-950/60 border-slate-800/80 text-slate-500"
                }`}
              >
                <div className="flex justify-center mb-1">
                  {isActive ? (
                    <Loader2 className="w-4 h-4 animate-spin text-indigo-300" />
                  ) : isDone ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <Circle className="w-4 h-4 opacity-50" />
                  )}
                </div>
                <div className="text-[11px] font-medium">{stage.label}</div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Live Investigation Trace ({events.length} events)
          </div>
          {status === "running" && (
            <span className="inline-flex items-center gap-1.5 text-xs text-indigo-300">
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
              Streaming SSE…
            </span>
          )}
        </div>
        <div className="max-h-[460px] overflow-y-auto divide-y divide-slate-800/60 font-mono text-xs">
          {events.length === 0 ? (
            <div className="p-6 text-center text-slate-500">Waiting for workflow events…</div>
          ) : (
            events.map((ev) => (
              <div key={ev.seq} className="px-4 py-2.5 flex items-start gap-3 hover:bg-slate-800/30">
                <span className="text-slate-600 shrink-0 w-7">#{ev.seq}</span>
                <span className="shrink-0 mt-0.5">{eventIcon(ev.event_type)}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-indigo-300 font-semibold">{ev.node}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                      {ev.event_type}
                    </span>
                    <span className="text-[10px] text-slate-500 ml-auto">
                      {new Date(ev.timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  <div className="text-slate-300 mt-0.5 break-words font-sans text-xs">
                    {ev.message}
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

function eventIcon(type: string) {
  switch (type) {
    case "tool_call":
      return <Search className="w-3.5 h-3.5 text-cyan-400" />;
    case "evidence_added":
      return <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />;
    case "gap_detected":
    case "warning":
      return <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />;
    case "error":
      return <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />;
    case "node_start":
      return <Wrench className="w-3.5 h-3.5 text-indigo-400" />;
    default:
      return <Sparkles className="w-3.5 h-3.5 text-slate-400" />;
  }
}
