import { useCallback, useEffect, useState } from "react";
import { Eye, Lock, Radar } from "lucide-react";
import {
  api,
  clearStoredSession,
  getStoredSession,
  type SessionInfo,
} from "./api/client";
import { Layout, type NavTab } from "./components/Layout";
import { LoginView } from "./components/LoginView";
import { EvaluationsPage } from "./pages/EvaluationsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { InvestigationDetailPage } from "./pages/InvestigationDetailPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { NewInvestigationPage } from "./pages/NewInvestigationPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { HealthResponse } from "./types";

const DEMO_INV_ID = "inv_demo_solar_wind";
type GuestView = "login" | "example";

export default function App() {
  const [session, setSession] = useState<SessionInfo | null>(() => getStoredSession());
  const [guestView, setGuestView] = useState<GuestView>("login");
  const [tab, setTab] = useState<NavTab>("new");
  const [activeInvId, setActiveInvId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const refreshHealth = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    if (session) {
      refreshHealth();
      api.checkSession().catch(() => {
        clearStoredSession();
        setSession(null);
        setGuestView("login");
      });
    }
  }, [session, refreshHealth]);

  // Remind user to download reports before closing the browser tab during a private session
  useEffect(() => {
    if (!session) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue =
        "Your private session and BYOK key will be cleared when you leave. Download your reports first!";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [session]);

  const handleLoggedIn = (sess: SessionInfo) => {
    setSession(sess);
    setTab("new");
  };

  const handleLogoutWipe = async () => {
    try {
      await api.wipeSession();
    } catch {
      // Clear local state regardless
    }
    clearStoredSession();
    setSession(null);
    setActiveInvId(null);
    setGuestView("login");
  };

  const openInvestigation = (id: string) => {
    setActiveInvId(id);
    setTab("detail");
  };

  // Logged-out visitors ONLY see the Login Page and the Example Report.
  if (!session) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
        <header className="border-b border-slate-800/80 bg-slate-950/95 px-6 py-4">
          <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shadow-lg shadow-indigo-500/20">
                <Radar className="w-4 h-4 text-white" />
              </div>
              <div>
                <div className="font-semibold text-sm tracking-tight text-white">Sentinel AI</div>
                <div className="text-[10px] text-slate-400">Open-Source Investigation Platform</div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setGuestView("example")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                  guestView === "example"
                    ? "bg-indigo-500/15 border-indigo-500/40 text-indigo-200"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:text-white"
                }`}
              >
                <Eye className="w-3.5 h-3.5" />
                Example Report
              </button>
              <button
                onClick={() => setGuestView("login")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                  guestView === "login"
                    ? "bg-indigo-600 border-indigo-500 text-white"
                    : "bg-slate-900 border-slate-700 text-slate-200 hover:border-indigo-500/50"
                }`}
              >
                <Lock className="w-3.5 h-3.5" />
                Login
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 max-w-5xl w-full mx-auto px-6 py-8">
          {guestView === "login" ? (
            <LoginView
              onLoggedIn={handleLoggedIn}
              onExploreDemo={() => setGuestView("example")}
            />
          ) : (
            <InvestigationDetailPage
              invId={DEMO_INV_ID}
              onBack={() => setGuestView("login")}
              isGuest
            />
          )}
        </main>
      </div>
    );
  }

  return (
    <Layout
      activeTab={tab}
      onNavigate={setTab}
      health={health}
      session={session}
      onLogoutWipe={handleLogoutWipe}
    >
      {tab === "new" && <NewInvestigationPage onCreated={openInvestigation} />}
      {tab === "detail" && activeInvId && (
        <InvestigationDetailPage
          invId={activeInvId}
          onBack={() => setTab("history")}
        />
      )}
      {tab === "history" && <HistoryPage onOpen={openInvestigation} />}
      {tab === "knowledge" && <KnowledgeBasePage />}
      {tab === "evals" && <EvaluationsPage onOpenInvestigation={openInvestigation} />}
      {tab === "settings" && (
        <SettingsPage health={health} onRefreshHealth={refreshHealth} />
      )}
    </Layout>
  );
}
