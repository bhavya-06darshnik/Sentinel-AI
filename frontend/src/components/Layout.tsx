import React from "react";
import {
  Activity,
  Database,
  History,
  Radar,
  Settings,
  Sparkles,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { HealthResponse } from "../types";

export type NavTab = "new" | "detail" | "history" | "knowledge" | "evals" | "settings";

interface LayoutProps {
  activeTab: NavTab;
  onNavigate: (tab: NavTab) => void;
  health: HealthResponse | null;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ReactNode }> = [
  { id: "new", label: "New Investigation", icon: <Sparkles className="w-4 h-4" /> },
  { id: "history", label: "Investigations", icon: <History className="w-4 h-4" /> },
  { id: "knowledge", label: "Knowledge Base", icon: <Database className="w-4 h-4" /> },
  { id: "evals", label: "DeepEval Hub", icon: <Activity className="w-4 h-4" /> },
  { id: "settings", label: "Settings & Health", icon: <Settings className="w-4 h-4" /> },
];

export const Layout: React.FC<LayoutProps> = ({ activeTab, onNavigate, health, children }) => {
  const connected = Boolean(health?.llm_reachable);
  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-slate-950/95 flex flex-col">
        <div className="px-5 py-5 border-b border-slate-800/80">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <Radar className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="font-semibold text-sm tracking-tight text-white">Sentinel AI</div>
              <div className="text-[11px] text-slate-400">Open-Source Investigation</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = activeTab === item.id || (item.id === "history" && activeTab === "detail");
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-900 border border-transparent"
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/80 space-y-2.5">
          <button
            onClick={() => onNavigate("settings")}
            className="w-full text-left p-2.5 rounded-lg bg-slate-900/90 border border-slate-800 hover:border-slate-700 transition-colors cursor-pointer"
          >
            <div className="flex items-center gap-2 text-xs font-medium">
              {connected ? (
                <>
                  <Wifi className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-emerald-300">LLM Connected</span>
                </>
              ) : (
                <>
                  <WifiOff className="w-3.5 h-3.5 text-amber-400" />
                  <span className="text-amber-300">LLM Offline</span>
                </>
              )}
            </div>
            <div className="mt-1 text-[11px] text-slate-400 font-mono truncate">
              {health?.provider ?? "checking…"} · {health?.settings.investigator_model ?? "—"}
            </div>
            <div className="mt-0.5 text-[10px] text-slate-500">
              RAG: {health?.rag_backend ?? "—"}
            </div>
          </button>
          <div className="text-[10px] text-slate-500 text-center">
            LangChain · LangGraph · DeepEval
          </div>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-x-hidden">
        <div className="max-w-6xl mx-auto px-6 py-8">{children}</div>
      </main>
    </div>
  );
};
