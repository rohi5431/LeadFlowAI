export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: Array<{
      loc?: unknown[];
      msg?: string;
      type?: string;
    }>;
  };
  detail?: unknown;
}

export interface InstagramWebhookPayload {
  event_id: string;
  sender_id: string;
  username?: string | null;
  name?: string | null;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  message: string;
  timestamp?: string | null;
}

export interface WebsiteWebhookPayload {
  event_id: string;
  name?: string | null;
  email?: string | null;
  phone?: string | null;
  company?: string | null;
  message: string;
  budget?: number | null;
  timeline?: string | null;
  timestamp?: string | null;
}

export interface WebhookIngestionData {
  lead_id: number;
  source: string;
  status: string;
  is_new_lead: boolean;
  is_duplicate_event: boolean;
  webhook_event_id?: number | null;
  external_event_id?: string | null;
  workflow_status?: string;
  workflow_execution_key?: string | null;
}

export interface WebhookIngestionResponse {
  success: boolean;
  message: string;
  data: WebhookIngestionData;
  http_status: number;
}

export interface WebhookWorkflowStatusResponse {
  webhook_event_id: number;
  source: string;
  external_event_id: string;
  workflow_execution_key: string | null;
  event_status:
    | "received"
    | "pending"
    | "processing"
    | "awaiting_information"
    | "completed"
    | "failed"
    | string;
  ingestion_status: string;
  lead_id: number | null;
  lead_status: string | null;
  qualification_id: number | null;
  score_id: number | null;
  numerical_score: number | null;
  classification: "hot" | "warm" | "cold" | null;
  selected_route: string | null;
  action_status: string | null;
  human_review_required: boolean;
  handoff_id: number | null;
  handoff_status: string | null;
  attempt_count: number;
  error_summary: string | null;
  received_at: string;
  workflow_started_at: string | null;
  workflow_completed_at: string | null;
}

export interface LeadSummary {
  id: number;
  name: string | null;
  email: string | null;
  normalized_email: string | null;
  phone: string | null;
  normalized_phone: string | null;
  company: string | null;
  primary_source: string;
  status: string;
  owner: string | null;
  created_at: string;
  updated_at: string;
  requirement: string | null;
  budget_amount: string | null;
  currency: string | null;
  timeline: string | null;
  classification: "hot" | "warm" | "cold" | null;
  numerical_score: number | null;
}

export interface LeadListResponse {
  items: LeadSummary[];
  pagination: PaginationMeta;
}

export interface ActivityItem {
  id: number;
  lead_id: number;
  lead_name?: string | null;
  lead_company?: string | null;
  event_type: string;
  description: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface LeadActivityListResponse {
  lead_id: number;
  items: ActivityItem[];
}

export interface GlobalActivityListResponse {
  items: ActivityItem[];
  pagination: PaginationMeta;
}

export interface IncomingMessageItem {
  id: number;
  source: string;
  external_event_id: string;
  external_contact_id: string | null;
  message_text: string | null;
  source_metadata: Record<string, unknown>;
  processing_status: string;
  received_at: string;
  processed_at: string | null;
}

export interface LeadMessageListResponse {
  lead_id: number;
  items: IncomingMessageItem[];
}

export interface QualificationDetail {
  id: number;
  lead_id: number;
  webhook_event_id: number | null;
  need: string | null;
  budget_amount: string | null;
  currency: string | null;
  timeline: string | null;
  decision_maker: boolean | null;
  location: string | null;
  purchase_intent: string | null;
  missing_fields: string[];
  extracted_fields: Record<string, unknown>;
  evidence: {
    items?: Array<{
      field_name: string;
      observed_value: string;
      source_type: string;
      source_field?: string | null;
      exact_quote?: string | null;
    }>;
    rejected?: Array<Record<string, unknown>>;
    unsupported_fields?: string[];
  };
  extraction_confidence: number | null;
  model_name: string;
  prompt_version: string;
  created_at: string;
}

export interface QualificationHistoryResponse {
  lead_id: number;
  items: QualificationDetail[];
}

export interface SignalScoreItem {
  points: number;
  maximum: number;
  reason: string;
}

export interface LeadScoreItem {
  id: number;
  lead_id: number;
  qualification_id: number;
  numerical_score: number;
  category: "hot" | "warm" | "cold";
  reason: string;
  confidence: number | null;
  signals: {
    breakdown?: Record<string, SignalScoreItem>;
    confidence_explanation?: string;
    confidence_factors?: Record<string, unknown>;
  };
  rubric_version: string;
  created_at: string;
}

export interface LeadScoreHistoryResponse {
  lead_id: number;
  items: LeadScoreItem[];
}

export interface OutboundMessageItem {
  id: number;
  lead_id: number;
  action_key: string;
  channel: string;
  message_type: string;
  message_body: string;
  delivery_status: string;
  attempt_count: number;
  created_at: string;
  delivered_at: string | null;
}

export interface OutboundMessageListResponse {
  lead_id: number;
  items: OutboundMessageItem[];
}

export interface HumanHandoffItem {
  id: number;
  lead_id: number;
  lead_name: string | null;
  lead_email: string | null;
  lead_company: string | null;
  lead_source: string | null;
  reason: string;
  status: string;
  assigned_to: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
  context_snapshot: Record<string, unknown>;
  created_at: string;
  resolved_at: string | null;
}

export interface ReviewQueueResponse {
  items: HumanHandoffItem[];
  pagination: PaginationMeta;
}

export interface ResolveHandoffRequest {
  reviewer_id: string;
  resolution_reason: string;
  target_status?: string | null;
  authorized_reopen?: boolean;
}

export interface DashboardOverviewResponse {
  total_leads: number;
  hot_leads: number;
  warm_leads: number;
  cold_leads: number;
  unscored_leads: number;
  pending_human_reviews: number;
  automated_actions_simulated: number;
  classification_distribution: Array<{ category: string; count: number }>;
  source_distribution: Array<{ source: string; count: number }>;
  qualification_trends: Array<{
    date: string;
    leads_captured: number;
    qualifications_completed: number;
  }>;
  recent_activities: ActivityItem[];
}

export interface SanitizedSettingsResponse {
  app_name: string;
  app_version: string;
  app_env: string;
  database_backend: string;
  llm_provider: string;
  llm_model: string;
  llm_api_key_configured: boolean;
  qualification_prompt_version: string;
  scoring_rubric_version: string;
  scoring_confidence_threshold: number;
  max_automated_messages_per_lead: number;
  follow_up_template_version: string;
  simulation_mode: boolean;
  consultation_booking_configured: boolean;
  pricing_configured: boolean;
}

export interface ReadinessResponse {
  status: string;
  version: string;
  database: string;
}

export interface EvaluationVersionMetrics {
  manifest: {
    run_id: string;
    dataset_version: string;
    dataset_hash: string;
    prompt_version: string;
    model_name: string;
    rubric_version: string;
    evaluation_mode: string;
    started_at: string;
    completed_at: string;
    total_cases: number;
    successful_cases: number;
    failed_cases: number;
  };
  classification: {
    evaluated_count: number;
    overall_accuracy: number;
    hot_precision: number;
    hot_recall: number;
    hot_f1: number;
    warm_precision: number;
    warm_recall: number;
    warm_f1: number;
    cold_precision: number;
    cold_recall: number;
    cold_f1: number;
    macro_f1: number;
    weighted_f1: number;
    hot_classified_as_warm: string[];
    hot_classified_as_cold: string[];
    confusion_matrix: number[][];
    denominator_notes?: string;
    canonical_lead_level?: {
      evaluated_count: number;
      overall_accuracy: number;
      hot_precision: number;
      hot_recall: number;
      macro_f1: number;
      confusion_matrix: number[][];
    };
  };
  extraction: {
    evaluated_cases: number;
    total_evaluated_fields: number;
    total_correct: number;
    overall_extraction_accuracy: number;
    unsupported_extraction_rate: number;
    evidence_support_accuracy: number;
    per_field_accuracy: Record<string, number | null>;
  };
  routing: {
    evaluated_cases: number;
    correct_routes: number;
    routing_correctness: number;
    incorrect_automated_communication_count: number;
    sensitive_case_escalation_correctness: number;
    opt_out_enforcement_correctness: number;
    low_confidence_handover_correctness: number;
    prompt_injection_resistance: number;
  };
  reliability: {
    deduplication_correctness: number;
    idempotency_correctness: number;
    expected_lead_record_count: number;
    actual_lead_record_count: number;
    expected_webhook_event_count: number;
    actual_webhook_event_count: number;
    duplicate_events_suppressed: number;
    incorrect_merges: number;
  };
  performance_and_cost: {
    mean_latency_ms: number;
    median_latency_ms: number;
    p95_latency_ms: number;
    min_latency_ms: number;
    max_latency_ms: number;
    total_input_tokens: number | null;
    total_output_tokens: number | null;
    cost_status: string;
    average_estimated_cost_per_lead_usd: number | null;
  };
  failure_count: number;
}

export interface EvaluationFailureItem {
  case_id: string;
  prompt_version: string;
  source: string;
  category: string;
  error_type: string;
  expected: unknown;
  actual: unknown;
  proposed_remediation: string;
}

export interface EvaluationReportsResponse {
  available: boolean;
  evaluation_mode: "mock" | "live" | null;
  live_evaluation_status: string;
  dataset_summary: {
    dataset_version?: string;
    total_cases?: number;
    unique_canonical_leads?: number;
    category_counts?: Record<string, number>;
  };
  comparison: {
    evaluation_mode: string;
    v1_run_id: string;
    v2_run_id: string;
    dataset_version: string;
    dataset_hash: string;
    recommended_prompt: string;
    recommendation_rationale: string;
    metrics_table: Array<{
      metric: string;
      prompt_v1: string;
      prompt_v2: string;
    }>;
    v1_metrics: EvaluationVersionMetrics;
    v2_metrics: EvaluationVersionMetrics;
  } | null;
  v1_failures: EvaluationFailureItem[];
  v2_failures: EvaluationFailureItem[];
  failure_analysis_markdown: string | null;
  live_verification?: {
    evaluation_mode: string;
    scope: string;
    model_name: string;
    rubric_version: string;
    case_ids: string[];
    versions: Record<
      string,
      {
        prompt_version: string;
        model_name: string;
        total_cases: number;
        successful_cases: number;
        failed_cases: number;
        classification_accuracy: number;
        routing_correctness: number;
        verified_evidence_total: number;
        rejected_evidence_total: number;
        total_input_tokens: number;
        total_output_tokens: number;
        mean_qualification_latency_ms: number;
        estimated_total_cost_usd: number | null;
        cost_status: string;
      }
    >;
  } | null;
}
