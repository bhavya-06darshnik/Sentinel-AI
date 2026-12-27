import React from "react";
import { Download } from "lucide-react";
import { apiUrl, withSessionQuery } from "../api/client";

export const ExportMenu: React.FC<{ invId: string }> = ({ invId }) => {
  return (
    <div className="inline-flex items-center gap-1.5">
      {(["md", "json", "html"] as const).map((fmt) => (
        <a
          key={fmt}
          href={apiUrl(withSessionQuery(`/api/investigations/${invId}/export?format=${fmt}`))}
          download
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-indigo-500/60 text-xs text-slate-200 transition-colors"
        >
          <Download className="w-3.5 h-3.5" />
          {fmt.toUpperCase()}
        </a>
      ))}
    </div>
  );
};
