import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowUpDown, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { ClassificationBadge, StatusBadge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { ToastBanner, type ToastNotice } from "../components/Toast";
import { AddLeadButton } from "../components/leads/AddLeadButton";
import { AddLeadModal } from "../components/leads/AddLeadModal";
import { CaptureExplanationCard } from "../components/leads/CaptureExplanationCard";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import type {
  WebhookIngestionResponse,
  WebhookWorkflowStatusResponse,
} from "../types/api";
import { formatBudget, formatDateTime, formatLabel } from "../utils/format";

const PAGE_SIZE = 15;

export function LeadsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [searchInput, setSearchInput] = useState(
    searchParams.get("search") ?? ""
  );
  const [source, setSource] = useState(searchParams.get("source") ?? "");
  const [classification, setClassification] = useState(
    searchParams.get("classification") ?? ""
  );
  const [status, setStatus] = useState(searchParams.get("status") ?? "");
  const [sortBy, setSortBy] = useState(
    searchParams.get("sort_by") ?? "created_at"
  );
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">(
    searchParams.get("sort_order") === "asc" ? "asc" : "desc"
  );
  const [offset, setOffset] = useState(0);
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const [pollingEventId, setPollingEventId] = useState<number | null>(null);

  useEffect(() => {
    const q = searchParams.get("search") ?? "";
    const cls = searchParams.get("classification") ?? "";
    setSearchInput(q);
    setClassification(cls);
    setOffset(0);
  }, [searchParams]);

  const activeSearch = searchParams.get("search") ?? "";

  const { data, loading, error, reload } = useAsync(
    () =>
      apiClient.getLeads({
        limit: PAGE_SIZE,
        offset,
        source: source || undefined,
        classification: classification || undefined,
        status: status || undefined,
        search: activeSearch || undefined,
        sort_by: sortBy,
        sort_order: sortOrder,
      }),
    [offset, source, classification, status, activeSearch, sortBy, sortOrder]
  );

  const applySearch = (nextSearch: string) => {
    setOffset(0);
    const next = new URLSearchParams(searchParams);
    if (nextSearch.trim()) {
      next.set("search", nextSearch.trim());
    } else {
      next.delete("search");
    }
    setSearchParams(next, { replace: true });
  };

  const toggleSort = (col: string) => {
    setOffset(0);
    if (sortBy === col) {
      setSortOrder((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortOrder("desc");
    }
  };

  const total = data?.pagination.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  const applyWorkflowStatusToToast = (
    statusResp: WebhookWorkflowStatusResponse,
    prevToast: ToastNotice | null
  ): ToastNotice => {
    const prevWorkflow = prevToast?.workflow;
    const isDuplicate = prevWorkflow?.isDuplicate ?? false;
    const isTerminal =
      statusResp.event_status === "completed" ||
      statusResp.event_status === "awaiting_information" ||
      statusResp.event_status === "failed";

    let tone: ToastNotice["tone"] = prevToast?.tone ?? "info";
    if (!isDuplicate) {
      if (statusResp.event_status === "failed") {
        tone = "error";
      } else if (
        statusResp.event_status === "awaiting_information" ||
        statusResp.human_review_required
      ) {
        tone = "warning";
      } else if (statusResp.event_status === "completed") {
        tone = "success";
      }
    }

    return {
      tone,
      title: prevToast?.title ?? `Webhook workflow (${formatLabel(statusResp.event_status)})`,
      description: prevToast?.description ?? "",
      leadId: statusResp.lead_id ?? prevToast?.leadId,
      workflow: {
        webhookEventId: statusResp.webhook_event_id,
        externalEventId: statusResp.external_event_id,
        leadId: statusResp.lead_id ?? prevWorkflow?.leadId ?? 0,
        source: formatLabel(statusResp.source),
        leadStatus: statusResp.lead_status ?? prevWorkflow?.leadStatus ?? "new",
        recordAction: prevWorkflow?.recordAction ?? "CRM record persisted",
        isDuplicate,
        workflowStatus: statusResp.event_status,
        qualificationId: statusResp.qualification_id,
        scoreId: statusResp.score_id,
        numericalScore: statusResp.numerical_score,
        classification: statusResp.classification,
        selectedRoute: statusResp.selected_route,
        actionStatus: statusResp.action_status,
        humanReviewRequired: statusResp.human_review_required,
        handoffId: statusResp.handoff_id,
        handoffStatus: statusResp.handoff_status,
        errorSummary: statusResp.error_summary,
        polling: !isTerminal,
        retrying: false,
      },
    };
  };

  useEffect(() => {
    if (pollingEventId === null) return;
    let cancelled = false;
    let attempts = 0;
    let timerId: number | undefined;

    const pollOnce = async () => {
      attempts += 1;
      try {
        const statusResp = await apiClient.getWebhookEventStatus(pollingEventId);
        if (cancelled) return;

        setToast((prev) => applyWorkflowStatusToToast(statusResp, prev));

        const stillRunning =
          statusResp.event_status === "pending" ||
          statusResp.event_status === "processing";

        if (!stillRunning || attempts >= 60) {
          setPollingEventId(null);
          reload();
          window.dispatchEvent(new Event("leadflow:data-updated"));
          return;
        }
        timerId = window.setTimeout(pollOnce, 750);
      } catch {
        if (cancelled) return;
        if (attempts >= 5) {
          setPollingEventId(null);
          return;
        }
        timerId = window.setTimeout(pollOnce, 1000);
      }
    };

    timerId = window.setTimeout(pollOnce, 250);
    return () => {
      cancelled = true;
      if (timerId !== undefined) window.clearTimeout(timerId);
    };
  }, [pollingEventId, reload]);

  const handleRetryWorkflow = async (webhookEventId: number) => {
    setToast((prev) =>
      prev && prev.workflow
        ? { ...prev, workflow: { ...prev.workflow, retrying: true } }
        : prev
    );
    try {
      const statusResp = await apiClient.retryWebhookEvent(webhookEventId);
      setToast((prev) => applyWorkflowStatusToToast(statusResp, prev));
      reload();
      window.dispatchEvent(new Event("leadflow:data-updated"));
    } catch (err) {
      setToast((prev) =>
        prev && prev.workflow
          ? {
              ...prev,
              tone: "error",
              workflow: {
                ...prev.workflow,
                retrying: false,
                errorSummary:
                  err instanceof Error ? err.message : "Retry failed.",
              },
            }
          : prev
      );
    }
  };

  const handleLeadIngested = (res: WebhookIngestionResponse) => {
    setAddModalOpen(false);
    const { data: ingested, http_status } = res;
    const initialWfStatus = ingested.workflow_status ?? "received";
    const shouldPoll =
      ingested.webhook_event_id !== null &&
      ingested.webhook_event_id !== undefined;

    if (ingested.is_duplicate_event) {
      setToast({
        tone: "warning",
        title: "Duplicate webhook event ignored (HTTP 200)",
        description: `Idempotency guard matched an already-processed ${formatLabel(ingested.source)} event for lead #${ingested.lead_id}. No duplicate CRM mutation was performed.`,
        leadId: ingested.lead_id,
        workflow: {
          webhookEventId: ingested.webhook_event_id,
          externalEventId: ingested.external_event_id,
          leadId: ingested.lead_id,
          source: formatLabel(ingested.source),
          leadStatus: ingested.status,
          recordAction: "Duplicate replay suppressed",
          isDuplicate: true,
          workflowStatus: initialWfStatus,
          polling: false,
        },
      });
    } else if (http_status === 201 || ingested.is_new_lead) {
      setToast({
        tone: "success",
        title: `New CRM lead created via webhook (HTTP ${http_status})`,
        description: `Backend automatically validated, normalized, and persisted the ${formatLabel(ingested.source)} enquiry as lead #${ingested.lead_id}.`,
        leadId: ingested.lead_id,
        workflow: {
          webhookEventId: ingested.webhook_event_id,
          externalEventId: ingested.external_event_id,
          leadId: ingested.lead_id,
          source: formatLabel(ingested.source),
          leadStatus: ingested.status,
          recordAction: "CRM record created",
          isDuplicate: false,
          workflowStatus: initialWfStatus,
          polling: initialWfStatus === "pending" || initialWfStatus === "processing",
        },
      });
    } else {
      setToast({
        tone: "info",
        title: `Existing CRM lead updated via webhook (HTTP ${http_status})`,
        description: `Cross-channel identity resolution matched existing lead #${ingested.lead_id} from ${formatLabel(ingested.source)} and recorded the new enquiry.`,
        leadId: ingested.lead_id,
        workflow: {
          webhookEventId: ingested.webhook_event_id,
          externalEventId: ingested.external_event_id,
          leadId: ingested.lead_id,
          source: formatLabel(ingested.source),
          leadStatus: ingested.status,
          recordAction: "Existing CRM record updated",
          isDuplicate: false,
          workflowStatus: initialWfStatus,
          polling: initialWfStatus === "pending" || initialWfStatus === "processing",
        },
      });
    }

    if (shouldPoll && ingested.webhook_event_id) {
      setPollingEventId(ingested.webhook_event_id);
    }

    setOffset(0);
    reload();
    window.dispatchEvent(new Event("leadflow:data-updated"));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
            CRM Leads
          </h2>
          <p className="mt-1 text-sm text-[var(--secondary-text)]">
            Test automatic lead capture using simulated Instagram and website events.
          </p>
        </div>
        <AddLeadButton onClick={() => setAddModalOpen(true)} />
      </div>

      <ToastBanner
        toast={toast}
        onDismiss={() => {
          setPollingEventId(null);
          setToast(null);
        }}
        onRetryWorkflow={handleRetryWorkflow}
      />

      <AddLeadModal
        open={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        onSuccess={handleLeadIngested}
      />

      <Card>
        {/* Filter Toolbar */}
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--secondary-text)]" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => {
                setSearchInput(e.target.value);
                applySearch(e.target.value);
              }}
              placeholder="Search name, company, or email..."
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] py-2 pl-9 pr-3 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by source"
            value={source}
            onChange={(e) => {
              setOffset(0);
              setSource(e.target.value);
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
          >
            <option value="">All Sources</option>
            <option value="instagram">Instagram</option>
            <option value="website">Website</option>
          </select>

          <select
            aria-label="Filter by classification"
            value={classification}
            onChange={(e) => {
              const value = e.target.value;
              setOffset(0);
              setClassification(value);
              const next = new URLSearchParams(searchParams);
              if (value) {
                next.set("classification", value);
              } else {
                next.delete("classification");
              }
              setSearchParams(next, { replace: true });
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
          >
            <option value="">All Classifications</option>
            <option value="hot">Hot</option>
            <option value="warm">Warm</option>
            <option value="cold">Cold</option>
            <option value="unscored">Unscored</option>
          </select>

          <select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setOffset(0);
              setStatus(e.target.value);
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="new">New</option>
            <option value="qualifying">Qualifying</option>
            <option value="awaiting_information">Awaiting Information</option>
            <option value="scored">Scored</option>
            <option value="follow_up_sent">Follow-up Sent</option>
            <option value="handed_over">Handed Over</option>
            <option value="parked">Parked</option>
            <option value="opted_out">Opted Out</option>
            <option value="closed">Closed</option>
          </select>
        </div>

        {loading ? (
          <LoadingState message="Fetching CRM leads..." />
        ) : error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No matching CRM leads"
            description="Adjust your filters or ingest an Instagram/website webhook event to populate the CRM."
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] text-xs font-semibold uppercase tracking-wide text-[var(--secondary-text)]">
                    <th className="py-3 pr-3">ID</th>
                    <th className="py-3 pr-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("name")}
                        className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"
                      >
                        Customer
                        <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-3 pr-3">Company</th>
                    <th className="py-3 pr-3">Source</th>
                    <th className="py-3 pr-3">Requirement</th>
                    <th className="py-3 pr-3">Budget</th>
                    <th className="py-3 pr-3">Timeline</th>
                    <th className="py-3 pr-3">Tier</th>
                    <th className="py-3 pr-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("score")}
                        className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"
                      >
                        Score
                        <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-3 pr-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("status")}
                        className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"
                      >
                        Status
                        <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("created_at")}
                        className="inline-flex items-center gap-1 hover:text-[var(--foreground)]"
                      >
                        Created
                        <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {data.items.map((lead) => (
                    <tr
                      key={lead.id}
                      className="transition-colors hover:bg-[var(--background)]"
                    >
                      <td className="py-3 pr-3 font-mono text-xs text-[var(--secondary-text)]">
                        #{lead.id}
                      </td>
                      <td className="py-3 pr-3">
                        <Link
                          to={`/leads/${lead.id}`}
                          className="font-medium text-[var(--primary)] hover:underline"
                        >
                          {lead.name || "Unnamed Lead"}
                        </Link>
                        {lead.email ? (
                          <div className="text-xs text-[var(--secondary-text)]">
                            {lead.email}
                          </div>
                        ) : null}
                      </td>
                      <td className="py-3 pr-3 text-[var(--foreground)]">
                        {lead.company || "—"}
                      </td>
                      <td className="py-3 pr-3 capitalize text-[var(--secondary-text)]">
                        {lead.primary_source}
                      </td>
                      <td className="max-w-[200px] truncate py-3 pr-3 text-xs text-[var(--foreground)]">
                        {lead.requirement || "Not yet extracted"}
                      </td>
                      <td className="whitespace-nowrap py-3 pr-3 text-xs text-[var(--foreground)]">
                        {formatBudget(lead.budget_amount, lead.currency)}
                      </td>
                      <td className="whitespace-nowrap py-3 pr-3 text-xs text-[var(--secondary-text)]">
                        {lead.timeline ? formatLabel(lead.timeline) : "Unknown"}
                      </td>
                      <td className="py-3 pr-3">
                        <ClassificationBadge category={lead.classification} />
                      </td>
                      <td className="py-3 pr-3 font-semibold text-[var(--foreground)]">
                        {lead.numerical_score !== null ? `${lead.numerical_score}` : "—"}
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={lead.status} />
                      </td>
                      <td className="whitespace-nowrap py-3 text-xs text-[var(--secondary-text)]">
                        {formatDateTime(lead.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border)] pt-4 text-xs text-[var(--secondary-text)]">
              <span>
                Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total} leads
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((p) => Math.max(0, p - PAGE_SIZE))}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 font-medium text-[var(--foreground)] disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev
                </button>
                <span>
                  Page {currentPage} of {pageCount}
                </span>
                <button
                  type="button"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset((p) => p + PAGE_SIZE)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-white px-2.5 py-1.5 font-medium text-[var(--foreground)] disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </>
        )}
      </Card>

      <CaptureExplanationCard />
    </div>
  );
}
