export type SourceType = "web" | "local_doc" | "academic" | "sql";
export type CredibilityTier = "high" | "medium" | "low" | "dataset";
export type ClaimStatus =
  | "supported"
  | "partially_supported"
  | "contradicted"
  | "insufficient_evidence";
export type InvestigationStatus =
  | "queued"
  | "running"
  | "awaiting_plan_review"
  | "completed"
  | "failed"
  | "cancelled";

export interface SubQuestionPlan {
  code: string;
  question: string;
  hypothesis: string;
  target_sources: SourceType[];
  search_queries: string[];
}

export interface InvestigationPlan {
  core_question: string;
  scope_summary: string;
  key_entities: string[];
  sub_questions: SubQuestionPlan[];
}

export interface EvidenceRecord {
  id: string;
  sub_question_code: string;
  source_type: SourceType;
  source_name: string;
  title: string;
  url: string | null;
  snippet: string;
  full_excerpt: string;
  content_hash: string;
  metadata: Record<string, unknown>;
  credibility_tier: CredibilityTier;
  relevance_score: number;
  retrieved_at: string;
}

export interface ClaimItem {
  id: string;
  sub_question_code: string;
  statement: string;
  status: ClaimStatus;
  confidence: number;
  supporting_evidence_ids: string[];
  contradicting_evidence_ids: string[];
  rationale: string;
}

export interface ContradictionItem {
  topic: string;
  description: string;
  evidence_ids: string[];
  severity: "low" | "medium" | "high";
}

export interface GapItem {
  sub_question_code: string;
  description: string;
  priority: "low" | "medium" | "high";
  suggested_sources: SourceType[];
}

export interface AuditResult {
  total_evidence: number;
  cited_evidence_ids: string[];
  broken_citation_ids: string[];
  unused_evidence_ids: string[];
  uncited_sentence_count: number;
  uncited_sentence_samples: string[];
  citation_coverage: number;
  source_type_counts: Record<string, number>;
  unique_domains: number;
  diversity_score: number;
  passed: boolean;
  warnings: string[];
}

export interface TraceEvent {
  seq: number;
  node: string;
  event_type: string;
  message: string;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface EvalMetric {
  metric_name: string;
  score: number;
  threshold: number;
  passed: boolean;
  reason: string;
}

export interface EvalRun {
  id: string;
  investigation_id?: string;
  question?: string;
  judge_model: string;
  provider: string;
  overall_score: number | null;
  status: string;
  duration_ms: number;
  error?: string | null;
  created_at: string;
  metrics: EvalMetric[];
}

export interface InvestigationSummary {
  id: string;
  question: string;
  status: InvestigationStatus;
  iteration_count: number;
  evidence_count: number;
  claim_count: number;
  latest_eval_score: number | null;
  audit: AuditResult | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface InvestigationDetail {
  id: string;
  question: string;
  status: InvestigationStatus;
  config: Record<string, unknown>;
  plan: InvestigationPlan | null;
  analysis: {
    corroborations?: string[];
    contradictions?: ContradictionItem[];
    gaps?: GapItem[];
    followup_rationale?: string;
  } | null;
  report_markdown: string;
  audit: AuditResult | null;
  iteration_count: number;
  error: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  sub_questions: Array<{
    code: string;
    question: string;
    hypothesis: string;
    target_sources: SourceType[];
    status: string;
    synthesis: string;
    confidence: number;
  }>;
  evidence: EvidenceRecord[];
  claims: ClaimItem[];
  trace_events: TraceEvent[];
  latest_eval: EvalRun | null;
}

export interface DocumentRecord {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  chunk_count: number;
  sha256: string;
  index_backend: string;
  created_at: string;
}

export interface DatasetRecord {
  id: string;
  name: string;
  filename: string;
  tables: Record<string, Array<{ name: string; type: string }>>;
  row_counts: Record<string, number>;
  created_at: string;
}

export interface RuntimeSettings {
  llm_provider: "ollama" | "openai_compatible";
  ollama_base_url: string;
  openai_base_url: string;
  openai_api_key_set: boolean;
  investigator_model: string;
  fast_model: string;
  judge_model: string;
  embedding_model: string;
  max_iterations: number;
  max_sub_questions: number;
  max_results_per_source: number;
  web_timeout_sec: number;
  sql_timeout_sec: number;
  sql_max_rows: number;
}

export interface HealthResponse {
  status: string;
  provider: string;
  llm_reachable: boolean;
  llm_detail: string;
  installed_models: string[];
  investigator_model_ready: boolean;
  embedding_model_ready: boolean;
  rag_backend: string;
  settings: RuntimeSettings;
  recommended_pulls: string[];
}

export interface SpanRecord {
  id: number;
  span_name: string;
  span_type: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  latency_ms: number;
  started_at: string;
}
