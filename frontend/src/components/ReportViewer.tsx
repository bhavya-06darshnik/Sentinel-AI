import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { EvidenceRecord } from "../types";

interface ReportViewerProps {
  markdown: string;
  evidence: EvidenceRecord[];
  onSelectEvidence: (ev: EvidenceRecord) => void;
}

const CITE_RE = /\[(E[\-\u2010-\u2015\u2212]\d{3,})\]/g;

export const ReportViewer: React.FC<ReportViewerProps> = ({
  markdown,
  evidence,
  onSelectEvidence,
}) => {
  const evMap = new Map(evidence.map((e) => [e.id, e]));

  // Rewrite inline [E-001] citations (including Unicode dashes) to custom clickable links
  const preprocessed = markdown.replace(CITE_RE, (_full, rawId: string) => {
    const id = rawId.replace(/[\u2010-\u2015\u2212]/g, "-");
    return `[[${id}]](#cite-${id})`;
  });

  if (!markdown.trim()) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-center text-slate-400">
        No report generated yet. Watch the Live Pipeline tab until synthesis finishes.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-7 report-prose">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children, ...props }) => {
            if (href && href.startsWith("#cite-")) {
              const evId = href.replace("#cite-", "");
              const ev = evMap.get(evId);
              return (
                <button
                  type="button"
                  onClick={() => ev && onSelectEvidence(ev)}
                  title={ev ? `${ev.id}: ${ev.title}` : `Unknown citation ${evId}`}
                  className={`inline-flex items-center mx-0.5 px-1.5 py-0.5 rounded text-[11px] font-mono font-semibold align-baseline transition-colors cursor-pointer ${
                    ev
                      ? "bg-indigo-500/20 text-indigo-300 border border-indigo-500/35 hover:bg-indigo-500/35"
                      : "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                  }`}
                >
                  {evId}
                </button>
              );
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer" {...props}>
                {children}
              </a>
            );
          },
        }}
      >
        {preprocessed}
      </ReactMarkdown>
    </div>
  );
};
