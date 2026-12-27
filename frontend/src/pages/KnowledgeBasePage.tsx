import React, { useEffect, useState } from "react";
import { Database, FileText, Play, Trash2, Upload } from "lucide-react";
import { api } from "../api/client";
import type { DatasetRecord, DocumentRecord } from "../types";

export const KnowledgeBasePage: React.FC = () => {
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const [uploadingDs, setUploadingDs] = useState(false);
  const [selectedDs, setSelectedDs] = useState<DatasetRecord | null>(null);
  const [sql, setSql] = useState("SELECT * FROM sqlite_master LIMIT 10");
  const [sqlResult, setSqlResult] = useState<{
    columns: string[];
    rows: unknown[][];
    row_count: number;
    truncated: boolean;
  } | null>(null);
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const refresh = async () => {
    const [d1, d2] = await Promise.all([api.listDocuments(), api.listDatasets()]);
    setDocs(d1.items);
    setDatasets(d2.items);
  };

  useEffect(() => {
    refresh().catch(() => {});
  }, []);

  const handleDocUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDoc(true);
    setMessage(null);
    try {
      const rec = await api.uploadDocument(file);
      setMessage({ type: "ok", text: `Indexed ${rec.filename} (${rec.chunk_count} chunks via ${rec.index_backend}).` });
      await refresh();
    } catch (err) {
      setMessage({ type: "err", text: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      setUploadingDoc(false);
      e.target.value = "";
    }
  };

  const handleDatasetUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingDs(true);
    setMessage(null);
    try {
      const rec = await api.uploadDataset(file);
      const firstTable = Object.keys(rec.tables)[0];
      setSelectedDs(rec);
      if (firstTable) setSql(`SELECT * FROM "${firstTable}" LIMIT 15`);
      setMessage({ type: "ok", text: `Imported dataset "${rec.name}" with ${Object.keys(rec.tables).length} table(s).` });
      await refresh();
    } catch (err) {
      setMessage({ type: "err", text: err instanceof Error ? err.message : "Dataset upload failed." });
    } finally {
      setUploadingDs(false);
      e.target.value = "";
    }
  };

  const handleRunSql = async () => {
    if (!selectedDs) return;
    setMessage(null);
    try {
      const res = await api.queryDataset(selectedDs.id, sql, 50);
      setSqlResult(res);
    } catch (err) {
      setSqlResult(null);
      setMessage({ type: "err", text: err instanceof Error ? err.message : "SQL query error." });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Knowledge Base & Data Sandbox</h1>
        <p className="text-sm text-slate-400 mt-1">
          Upload documents for local vector/FTS5 RAG and CSV or SQLite datasets for safe read-only SQL investigations.
        </p>
      </div>

      {message && (
        <div
          className={`rounded-lg px-4 py-2.5 text-xs border ${
            message.type === "ok"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              : "bg-rose-500/10 border-rose-500/30 text-rose-300"
          }`}
        >
          {message.text}
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-sm text-white">
              <FileText className="w-4 h-4 text-emerald-400" />
              Local RAG Documents ({docs.length})
            </div>
            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              {uploadingDoc ? "Indexing…" : "Upload PDF/MD/TXT"}
              <input type="file" accept=".pdf,.md,.txt,.csv" onChange={handleDocUpload} className="hidden" />
            </label>
          </div>
          <div className="divide-y divide-slate-800/70">
            {docs.map((d) => (
              <div key={d.id} className="py-2.5 flex items-center justify-between gap-3 text-xs">
                <div className="min-w-0">
                  <div className="text-slate-200 font-medium truncate">{d.filename}</div>
                  <div className="text-slate-500 font-mono text-[10px]">
                    {d.chunk_count} chunks · {d.index_backend} · {(d.size_bytes / 1024).toFixed(1)} KB
                  </div>
                </div>
                <button
                  onClick={async () => {
                    await api.deleteDocument(d.id);
                    await refresh();
                  }}
                  className="p-1.5 text-slate-500 hover:text-rose-400 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
            {docs.length === 0 && (
              <div className="py-6 text-center text-xs text-slate-500">
                No documents uploaded yet.
              </div>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-sm text-white">
              <Database className="w-4 h-4 text-amber-400" />
              Structured SQL Datasets ({datasets.length})
            </div>
            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-xs font-medium text-white cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              {uploadingDs ? "Importing…" : "Upload CSV / SQLite"}
              <input type="file" accept=".csv,.sqlite,.db" onChange={handleDatasetUpload} className="hidden" />
            </label>
          </div>
          <div className="divide-y divide-slate-800/70">
            {datasets.map((ds) => {
              const tables = Object.keys(ds.tables);
              return (
                <div
                  key={ds.id}
                  onClick={() => {
                    setSelectedDs(ds);
                    if (tables[0]) setSql(`SELECT * FROM "${tables[0]}" LIMIT 15`);
                  }}
                  className={`py-2.5 px-2 rounded-lg flex items-center justify-between gap-3 text-xs cursor-pointer ${
                    selectedDs?.id === ds.id ? "bg-amber-500/10" : "hover:bg-slate-800/40"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="text-slate-200 font-medium truncate">{ds.name}</div>
                    <div className="text-slate-500 font-mono text-[10px]">
                      Tables: {tables.map((t) => `${t} (${ds.row_counts[t] ?? 0})`).join(", ")}
                    </div>
                  </div>
                  <button
                    onClick={async (e) => {
                      e.stopPropagation();
                      await api.deleteDataset(ds.id);
                      if (selectedDs?.id === ds.id) setSelectedDs(null);
                      await refresh();
                    }}
                    className="p-1.5 text-slate-500 hover:text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })}
            {datasets.length === 0 && (
              <div className="py-6 text-center text-xs text-slate-500">
                No datasets uploaded yet.
              </div>
            )}
          </div>
        </div>
      </div>

      {selectedDs && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-white">
              Read-Only SQL Sandbox Preview — <span className="text-amber-300">{selectedDs.name}</span>
            </div>
            <button
              onClick={handleRunSql}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs text-white font-medium cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" /> Run SELECT
            </button>
          </div>
          <textarea
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            rows={3}
            className="w-full font-mono text-xs rounded-lg bg-slate-950 border border-slate-700 p-3 text-cyan-200 focus:outline-none focus:border-indigo-500"
          />
          {sqlResult && (
            <div className="overflow-x-auto rounded-lg border border-slate-800">
              <table className="w-full text-xs">
                <thead className="bg-slate-950 text-slate-400">
                  <tr>
                    {sqlResult.columns.map((c) => (
                      <th key={c} className="text-left px-3 py-2 font-mono">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 font-mono">
                  {sqlResult.rows.map((row, rIdx) => (
                    <tr key={rIdx}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className="px-3 py-1.5 text-slate-300 max-w-xs truncate">
                          {cell === null ? "NULL" : String(cell)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="px-3 py-1.5 bg-slate-950/70 text-[11px] text-slate-500">
                {sqlResult.row_count} row(s){sqlResult.truncated ? " (truncated)" : ""}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
