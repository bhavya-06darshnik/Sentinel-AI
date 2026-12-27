import { useCallback, useEffect, useState } from "react";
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

export default function App() {
  const [session, setSession] = useState<SessionInfo | null>(() => getStoredSession());
  const [tab, setTab] = useState<NavTab>(() => (getStoredSession() ? "new" : "detail"));
  const [activeInvId, setActiveInvId] = useState<string | null>(() =>
    getStoredSession() ? null : DEMO_INV_ID
  );
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const refreshHealth = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    refreshHealth();
    // Confirm stored session hasn't expired on the server
    if (getStoredSession()) {
      api.checkSession().catch(() => {
        clearStoredSession();
        setSession(null);
      });
    }
  }, [refreshHealth]);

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

  const handleNavigate = (next: NavTab) => {
    if (!session && (next === "new" || next === "knowledge")) {
      setTab("login");
      return;
    }
    setTab(next);
  };

  const handleLoggedIn = (sess: SessionInfo) => {
    setSession(sess);
    setTab("new");
  };

  const handleExploreDemo = () => {
    setActiveInvId(DEMO_INV_ID);
    setTab("detail");
  };

  const handleLogoutWipe = async () => {
    try {
      await api.wipeSession();
    } catch {
      // Clear local state regardless
    }
    clearStoredSession();
    setSession(null);
    setActiveInvId(DEMO_INV_ID);
    setTab("login");
  };

  const openInvestigation = (id: string) => {
    setActiveInvId(id);
    setTab("detail");
  };

  return (
    <Layout
      activeTab={tab}
      onNavigate={handleNavigate}
      health={health}
      session={session}
      onLogoutWipe={handleLogoutWipe}
    >
      {tab === "login" && (
        <LoginView onLoggedIn={handleLoggedIn} onExploreDemo={handleExploreDemo} />
      )}
      {tab === "new" &&
        (session ? (
          <NewInvestigationPage onCreated={openInvestigation} />
        ) : (
          <LoginView onLoggedIn={handleLoggedIn} onExploreDemo={handleExploreDemo} />
        ))}
      {tab === "detail" && activeInvId && (
        <InvestigationDetailPage
          invId={activeInvId}
          onBack={() => setTab(session ? "history" : "login")}
        />
      )}
      {tab === "history" && <HistoryPage onOpen={openInvestigation} />}
      {tab === "knowledge" &&
        (session ? (
          <KnowledgeBasePage />
        ) : (
          <LoginView onLoggedIn={handleLoggedIn} onExploreDemo={handleExploreDemo} />
        ))}
      {tab === "evals" && <EvaluationsPage onOpenInvestigation={openInvestigation} />}
      {tab === "settings" && (
        <SettingsPage health={health} onRefreshHealth={refreshHealth} />
      )}
    </Layout>
  );
}
