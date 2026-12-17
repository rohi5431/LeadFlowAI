import type {
  ApiErrorEnvelope,
  DashboardOverviewResponse,
  EvaluationReportsResponse,
  GlobalActivityListResponse,
  HumanHandoffItem,
  InstagramWebhookPayload,
  LeadActivityListResponse,
  LeadListResponse,
  LeadMessageListResponse,
  LeadScoreHistoryResponse,
  LeadScoreItem,
  LeadSummary,
  OutboundMessageListResponse,
  QualificationDetail,
  QualificationHistoryResponse,
  ReadinessResponse,
  ResolveHandoffRequest,
  ReviewQueueResponse,
  SanitizedSettingsResponse,
  WebhookIngestionResponse,
  WebhookWorkflowStatusResponse,
  WebsiteWebhookPayload,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

export interface ValidationDetail {
  loc?: unknown[];
  msg?: string;
  type?: string;
}

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: ValidationDetail[];

  constructor(
    message: string,
    status = 500,
    code = "api_error",
    details: ValidationDetail[] = []
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function requestWithStatus<T>(
  path: string,
  init?: RequestInit
): Promise<{ data: T; status: number }> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      ...init,
    });
  } catch {
    throw new ApiClientError(
      "Unable to reach the LeadFlow AI backend API. Check that the server is running.",
      0,
      "network_error"
    );
  }

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}`;
    let code = "http_error";
    let details: ValidationDetail[] = [];
    try {
      const payload = (await response.json()) as ApiErrorEnvelope;
      if (payload?.error?.message) {
        message = payload.error.message;
        code = payload.error.code ?? code;
        details = Array.isArray(payload.error.details)
          ? payload.error.details
          : [];
      }
    } catch {
      // Ignore non-JSON error body cleanly
    }
    throw new ApiClientError(message, response.status, code, details);
  }

  return { data: (await response.json()) as T, status: response.status };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const { data } = await requestWithStatus<T>(path, init);
  return data;
}

export interface LeadsQueryParams {
  limit?: number;
  offset?: number;
  source?: string;
  status?: string;
  search?: string;
  classification?: string;
  sort_by?: string;
  sort_order?: "asc" | "desc";
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== "") {
      qs.set(key, String(val));
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : "";
}

export const apiClient = {
  getOverview: () => request<DashboardOverviewResponse>("/dashboard/overview"),
  getSettings: () => request<SanitizedSettingsResponse>("/dashboard/settings"),
  getReadiness: () => request<ReadinessResponse>("/ready"),
  getEvaluationReports: () =>
    request<EvaluationReportsResponse>("/evaluation/reports"),

  getLeads: (params: LeadsQueryParams = {}) =>
    request<LeadListResponse>(
      `/leads${buildQuery({
        limit: params.limit,
        offset: params.offset,
        source: params.source,
        status: params.status,
        search: params.search,
        classification: params.classification,
        sort_by: params.sort_by,
        sort_order: params.sort_order,
      })}`
    ),
  getLead: (leadId: number) => request<LeadSummary>(`/leads/${leadId}`),
  getLeadMessages: (leadId: number) =>
    request<LeadMessageListResponse>(`/leads/${leadId}/messages`),
  getLeadQualifications: (leadId: number) =>
    request<QualificationHistoryResponse>(`/leads/${leadId}/qualifications`),
  getQualificationDetail: (qualificationId: number) =>
    request<QualificationDetail>(`/qualifications/${qualificationId}`),
  getLeadScores: (leadId: number) =>
    request<LeadScoreHistoryResponse>(`/leads/${leadId}/scores`),
  getScoreDetail: (scoreId: number) =>
    request<LeadScoreItem>(`/scores/${scoreId}`),
  getLeadOutboundMessages: (leadId: number) =>
    request<OutboundMessageListResponse>(`/leads/${leadId}/outbound-messages`),
  getLeadActivities: (leadId: number) =>
    request<LeadActivityListResponse>(`/leads/${leadId}/activities`),

  qualifyLead: (leadId: number) =>
    request<unknown>(`/leads/${leadId}/qualify`, { method: "POST" }),
  processLead: (leadId: number) =>
    request<unknown>(`/leads/${leadId}/process`, { method: "POST" }),
  ingestInstagramWebhook: async (
    payload: InstagramWebhookPayload
  ): Promise<WebhookIngestionResponse> => {
    const { data, status } = await requestWithStatus<
      Omit<WebhookIngestionResponse, "http_status">
    >("/webhooks/instagram", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return { ...data, http_status: status };
  },
  ingestWebsiteWebhook: async (
    payload: WebsiteWebhookPayload
  ): Promise<WebhookIngestionResponse> => {
    const { data, status } = await requestWithStatus<
      Omit<WebhookIngestionResponse, "http_status">
    >("/webhooks/website", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return { ...data, http_status: status };
  },
  getWebhookEventStatus: (eventId: number | string) =>
    request<WebhookWorkflowStatusResponse>(
      `/webhooks/events/${encodeURIComponent(String(eventId))}/status`
    ),
  retryWebhookEvent: (eventId: number | string) =>
    request<WebhookWorkflowStatusResponse>(
      `/webhooks/events/${encodeURIComponent(String(eventId))}/retry`,
      { method: "POST" }
    ),

  getReviewQueue: (params: {
    status?: string;
    reason?: string;
    limit?: number;
    offset?: number;
  }) =>
    request<ReviewQueueResponse>(
      `/review-queue${buildQuery({
        status: params.status,
        reason: params.reason,
        limit: params.limit,
        offset: params.offset,
      })}`
    ),
  resolveHandoff: (handoffId: number, payload: ResolveHandoffRequest) =>
    request<HumanHandoffItem>(`/review-queue/${handoffId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getGlobalActivities: (params: {
    limit?: number;
    offset?: number;
    event_type?: string;
    lead_id?: number;
    search?: string;
  }) =>
    request<GlobalActivityListResponse>(
      `/activities${buildQuery({
        limit: params.limit,
        offset: params.offset,
        event_type: params.event_type,
        lead_id: params.lead_id,
        search: params.search,
      })}`
    ),
};
