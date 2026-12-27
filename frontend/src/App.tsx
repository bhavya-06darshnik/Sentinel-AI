import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { Layout, type NavTab } from "./components/Layout";
import { EvaluationsPage } from "./pages/EvaluationsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { InvestigationDetailPage } from "./pages/InvestigationDetailPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { NewInvestigationPage } from "./pages/NewInvestigationPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { HealthResponse } from "./types";

export default function App() {
  const [tab, setTab] = useState<NavTab>("new");
  const [activeInvId, setActiveInvId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const refreshHealth = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  const openInvestigation = (id: string) => {
    setActiveInvId(id);
    setTab("detail");
  };

  return (
    <Layout activeTab={tab} onNavigate={setTab} health={health}>
      {tab === "new" && <NewInvestigationPage onCreated={openInvestigation} />}
      {tab === "detail" && activeInvId && (
        <InvestigationDetailPage invId={activeInvId} onBack={() => setTab("history")} />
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
