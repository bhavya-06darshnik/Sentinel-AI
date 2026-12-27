import React, { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Loader2, Square } from "lucide-react";
import { api, subscribeInvestigationStream } from "../api/client";
import { EvalScorecard } from "../components/EvalScorecard";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { EvidenceMatrix } from "../components/EvidenceMatrix";
import { ExportMenu } from "../components/ExportMenu";
import { LivePipeline } from "../components/LivePipeline";
import { PlanReviewModal } from "../components/PlanReviewModal";
import { ReportViewer } from "../components/ReportViewer";
import type {
  EvidenceRecord,
  InvestigationDetail,
  InvestigationPlan,
  SpanRecord,
  TraceEvent,
} from "../types";

interface InvestigationDetailPageProps {
  invId: string;
  onBack: () => void;
  isGuest?: boolean;
}

type InnerTab = "pipeline" | "report" | "evidence" | "eval";

export const InvestigationDetailPage: React.FC<InvestigationDetailPageProps> = ({
  invId,
  onBack,
  isGuest = false,
}) => {
  const [detail, setDetail] = useState<InvestigationDetail | null>(null);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [spans, setSpans] = useState<SpanRecord[]>([]);
  const [tab, setTab] = useState<InnerTab>("pipeline");
  const [selectedEvidence, setSelectedEvidence] = useState<EvidenceRecord | null>(null);
  const [resuming, setResuming] = useState(false);
  const [runningEval, setRunningEval] = useState(false);
  const [error, setError] = useState("");

  const loadDetail = useCallback(async () => {
    try {
      const d = await api.getInvestigation(invId);
      setDetail(d);
      setEvents(d.trace_events || []);
      if (d.status === "completed" && d.report_markdown) {
        setTab((prev) => (prev === "pipeline" ? "report" : prev));
      }
      const sp = await api.getSpans(invId);
      setSpans(sp.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load investigation.");
    }
  }, [invId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  useEffect(() => {
    if (!detail) return;
    if (["completed", "failed", "cancelled", "awaiting_plan_review"].includes(detail.status)) {
      return;
    }
    const lastSeq = events.length ? events[events.length - 1].seq : 0;
    const unsub = subscribeInvestigationStream(invId, lastSeq, {
      onTrace: (ev) => {
        setEvents((prev) => (prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev]));
      },
      onDone: () => {
        loadDetail();
      },
    });
    return unsub;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [invId, detail?.status]);

  const handleResume = async (editedPlan: InvestigationPlan) => {
    setResuming(true);
    try {
      await api.resumeInvestigation(invId, editedPlan);
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resume plan.");
    } finally {
      setResuming(false);
    }
  };

  const handleCancel = async () => {
    await api.cancelInvestigation(invId);
    await loadDetail();
  };

  const handleRunEval = async () => {
    setRunningEval(true);
    setError("");
    try {
      await api.runEval(invId);
      await loadDetail();
      setTab("eval");
    } catch (err) {
      setError(err instanceof Error ? err.message : "DeepEval run failed.");
    } finally {
      setRunningEval(false);
    }
  };

  if (!detail && !error) {
    return (
      <div className="flex items-center justify-center py-20 text-slate-400 gap-2">
        <Loader2 className="w-5 h-5 animate-spin" /> Loading investigation…
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-6 text-rose-300">
        {error}
      </div>
    );
  }

  const statusColor =
    detail.status === "completed"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
      : detail.status === "running" || detail.status === "queued"
      ? "bg-indigo-500/15 text-indigo-300 border-indigo-500/30"
      : detail.status === "awaiting_plan_review"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
      : "bg-rose-500/15 text-rose-300 border-rose-500/30";

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="space-y-2 min-w-0">
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />{" "}
            {isGuest ? "Back to Login" : "Back to Investigations"}
          </button>
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`text-xs font-medium px-2.5 py-0.5 rounded-full border ${statusColor}`}>
              {detail.status.replace(/_/g, " ")}
            </span>
            <span className="font-mono text-xs text-slate-500">{detail.id}</span>
            <span className="text-xs text-slate-500">
              {detail.evidence.length} evidence · {detail.claims.length} claims · {detail.iteration_count} round(s)
            </span>
          </div>
          <h1 className="text-xl font-semibold text-white leading-snug">{detail.question}</h1>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {detail.status === "running" && (
            <button
              onClick={handleCancel}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs hover:bg-rose-500/25 cursor-pointer"
            >
              <Square className="w-3 h-3" /> Cancel
            </button>
          )}
          <ExportMenu invId={invId} />
        </div>
      </div>

      {detail.config?.demo ? (
        <div className="rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-4 py-2.5 text-xs text-indigo-200">
          <strong>Example Report (Read-Only Demo):</strong> Explore clickable citations, Evidence Drawer, and DeepEval metrics with zero API calls. Start a <strong>Private Session</strong> to run your own topic with BYOK!
        </div>
      ) : (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          <strong>Reminder — 6-Hour Auto-Wipe:</strong> This private session&apos;s data (investigations, uploads, and keys) is permanently cleared after 6 hours of inactivity or when you click <strong>Logout &amp; Wipe Data</strong>. Please download <strong>MD / JSON / HTML</strong> before leaving!
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {detail.error && detail.status === "failed" && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          <strong>Workflow error:</strong> {detail.error}
        </div>
      )}

      {detail.status === "awaiting_plan_review" && detail.plan && (
        <PlanReviewModal plan={detail.plan} onApprove={handleResume} submitting={resuming} />
      )}

      <div className="flex gap-1 border-b border-slate-800">
        {(
          [
            { id: "pipeline", label: `Live Pipeline (${events.length})` },
            { id: "report", label: "Traceable Report" },
            { id: "evidence", label: `Evidence & Claims (${detail.evidence.length})` },
            { id: "eval", label: "Audit & DeepEval" },
          ] as Array<{ id: InnerTab; label: string }>
        ).map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`px-4 py-2.5 text-xs font-medium border-b-2 transition-colors cursor-pointer ${
              tab === t.id
                ? "border-indigo-500 text-indigo-300"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "pipeline" && <LivePipeline status={detail.status} events={events} />}
      {tab === "report" && (
        <ReportViewer
          markdown={detail.report_markdown}
          evidence={detail.evidence}
          onSelectEvidence={setSelectedEvidence}
        />
      )}
      {tab === "evidence" && (
        <EvidenceMatrix
          evidence={detail.evidence}
          claims={detail.claims}
          contradictions={detail.analysis?.contradictions ?? []}
          onSelectEvidence={setSelectedEvidence}
        />
      )}
      {tab === "eval" && (
        <EvalScorecard
          audit={detail.audit}
          evalRun={detail.latest_eval}
          spans={spans}
          runningEval={runningEval}
          canRunEval={Boolean(detail.report_markdown) && !isGuest && !detail.config?.demo}
          onRunEval={handleRunEval}
        />
      )}

      <EvidenceDrawer evidence={selectedEvidence} onClose={() => setSelectedEvidence(null)} />
    </div>
  );
};
