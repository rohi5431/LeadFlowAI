import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Cpu,
  MessageSquare,
  Play,
  Send,
  ShieldCheck,
} from "lucide-react";
import { Badge, ClassificationBadge, StatusBadge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import { formatBudget, formatDateTime, formatLabel } from "../utils/format";

type DetailTab = "qualification" | "scoring" | "actions" | "timeline";

export function LeadDetailPage() {
  const { leadId } = useParams<{ leadId: string }>();
  const numericId = Number(leadId);
  const [activeTab, setActiveTab] = useState<DetailTab>("qualification");
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const { data, loading, error, reload } = useAsync(async () => {
    const [lead, messages, qualifications, scores, outbound, activities] =
      await Promise.all([
        apiClient.getLead(numericId),
        apiClient.getLeadMessages(numericId),
        apiClient.getLeadQualifications(numericId),
        apiClient.getLeadScores(numericId),
        apiClient.getLeadOutboundMessages(numericId),
        apiClient.getLeadActivities(numericId),
      ]);

    const latestQualSummary =
      qualifications.items.length > 0
        ? qualifications.items[qualifications.items.length - 1]
        : null;
    const latestScoreSummary =
      scores.items.length > 0 ? scores.items[scores.items.length - 1] : null;

    const [latestQualDetail, latestScoreDetail] = await Promise.all([
      latestQualSummary
        ? apiClient.getQualificationDetail(latestQualSummary.id)
        : Promise.resolve(null),
      latestScoreSummary
        ? apiClient.getScoreDetail(latestScoreSummary.id)
        : Promise.resolve(null),
    ]);

    return {
      lead,
      messages: messages.items,
      qualifications: qualifications.items,
      scores: scores.items,
      latestQual: latestQualDetail,
      latestScore: latestScoreDetail,
      outbound: outbound.items,
      activities: activities.items,
    };
  }, [numericId]);

  if (!Number.isFinite(numericId) || numericId <= 0) {
    return <ErrorState message="Invalid lead identifier." />;
  }
  if (loading) return <LoadingState message="Loading lead dossier..." />;
  if (error || !data) {
    return (
      <ErrorState
        message={error ?? "Unable to load lead details."}
        onRetry={reload}
      />
    );
  }

  const {
    lead,
    messages,
    latestQual,
    latestScore,
    outbound,
    activities,
  } = data;
  const extracted = (latestQual?.extracted_fields ?? {}) as Record<string, unknown>;
  const clarifications = Array.isArray(extracted.clarification_questions)
    ? (extracted.clarification_questions as string[])
    : [];
  const riskFlags = (extracted.risk_flags ?? {}) as Record<string, boolean>;
  const breakdown = latestScore?.signals?.breakdown ?? {};
  const confFactors = (latestScore?.signals?.confidence_factors ?? {}) as Record<
    string,
    unknown
  >;

  const runPipelineStep = async (step: "qualify" | "process") => {
    setActionBusy(step);
    setActionError(null);
    setActionMessage(null);
    try {
      if (step === "qualify") {
        await apiClient.qualifyLead(lead.id);
        setActionMessage("AI qualification completed and snapshot saved.");
      } else {
        await apiClient.processLead(lead.id);
        setActionMessage("Deterministic scoring, routing, and simulated action executed.");
      }
      reload();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Pipeline step failed.");
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/leads"
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-[var(--background)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Leads
          </Link>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-2xl font-semibold tracking-tight">
                {lead.name || `Lead #${lead.id}`}
              </h2>
              <ClassificationBadge category={latestScore?.category} />
              <StatusBadge status={lead.status} />
            </div>
            <p className="text-xs text-[var(--secondary-text)]">
              Lead #{lead.id} • Primary source: {lead.primary_source} • Created{" "}
              {formatDateTime(lead.created_at)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={actionBusy !== null}
            onClick={() => runPipelineStep("qualify")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-white px-3.5 py-2 text-xs font-medium text-[var(--foreground)] hover:bg-[var(--background)] disabled:opacity-50"
          >
            <Cpu className="h-3.5 w-3.5 text-[var(--primary)]" />
            {actionBusy === "qualify" ? "Qualifying..." : "Run Qualification"}
          </button>
          <button
            type="button"
            disabled={actionBusy !== null || !latestQual}
            onClick={() => runPipelineStep("process")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--primary-hover)] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {actionBusy === "process" ? "Processing..." : "Score & Process"}
          </button>
        </div>
      </div>

      {actionMessage ? (
        <div className="flex items-center gap-2 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] px-4 py-2.5 text-xs font-medium text-[#047857]">
          <CheckCircle2 className="h-4 w-4" />
          {actionMessage}
        </div>
      ) : null}
      {actionError ? (
        <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#B91C1C]">
          {actionError}
        </div>
      ) : null}

      {/* Customer Overview + Inbound Enquiries */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Customer Overview">
          <dl className="space-y-2.5 text-sm">
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Name</dt>
              <dd className="font-medium">{lead.name || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Email</dt>
              <dd className="truncate font-mono text-xs">{lead.email || "Not provided"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Phone</dt>
              <dd className="font-mono text-xs">{lead.phone || "Not provided"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Company</dt>
              <dd>{lead.company || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Primary Source</dt>
              <dd className="capitalize">{lead.primary_source}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--secondary-text)]">Current Status</dt>
              <dd>
                <StatusBadge status={lead.status} />
              </dd>
            </div>
          </dl>
        </Card>

        <Card
          title="Inbound Enquiry Messages"
          subtitle="Stored webhook payloads preserved per channel"
          className="lg:col-span-2"
        >
          {messages.length === 0 ? (
            <EmptyState
              title="No inbound messages"
              description="No webhook events are attached to this lead yet."
            />
          ) : (
            <div className="space-y-3">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="inline-flex items-center gap-1.5 font-medium capitalize text-[var(--foreground)]">
                      <MessageSquare className="h-3.5 w-3.5 text-[var(--primary)]" />
                      {msg.source} ({msg.external_event_id})
                    </span>
                    <span className="text-[var(--secondary-text)]">
                      {formatDateTime(msg.received_at)}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-[var(--foreground)]">
                    {msg.message_text || "(Empty message)"}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Section Navigation */}
      <div className="flex flex-wrap gap-2 border-b border-[var(--border)] pb-2">
        {(
          [
            ["qualification", "Qualification & Evidence"],
            ["scoring", "Scoring & Signals"],
            ["actions", `Outbound Actions (${outbound.length})`],
            ["timeline", `Activity Timeline (${activities.length})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key)}
            className={`rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${
              activeTab === key
                ? "bg-[var(--primary)] text-white"
                : "bg-white text-[var(--secondary-text)] hover:text-[var(--foreground)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === "qualification" ? (
        latestQual ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card
              title="Structured AI Qualification"
              subtitle={`Model: ${latestQual.model_name} • Prompt: ${latestQual.prompt_version}`}
            >
              <dl className="divide-y divide-[var(--border)] text-sm">
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Business Requirement</dt>
                  <dd className="text-right font-medium">
                    {latestQual.need || "Unknown"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Budget</dt>
                  <dd className="text-right font-medium">
                    {formatBudget(latestQual.budget_amount, latestQual.currency)}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Timeline</dt>
                  <dd className="text-right">
                    {latestQual.timeline || "Unknown"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Decision Maker</dt>
                  <dd className="capitalize">
                    {latestQual.decision_maker === true
                      ? "Yes"
                      : latestQual.decision_maker === false
                        ? "No"
                        : "Unknown"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Purchase Intent</dt>
                  <dd className="capitalize">
                    {latestQual.purchase_intent || "Unknown"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-[var(--secondary-text)]">Extraction Confidence</dt>
                  <dd className="font-semibold">
                    {latestQual.extraction_confidence !== null
                      ? latestQual.extraction_confidence.toFixed(2)
                      : "N/A"}
                  </dd>
                </div>
              </dl>

              <div className="mt-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--secondary-text)]">
                  Missing Fields
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {latestQual.missing_fields.length > 0 ? (
                    latestQual.missing_fields.map((field) => (
                      <Badge key={field} tone="warm">
                        {field}
                      </Badge>
                    ))
                  ) : (
                    <Badge tone="success">None</Badge>
                  )}
                </div>
              </div>

              {clarifications.length > 0 ? (
                <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--background)] p-3">
                  <p className="text-xs font-semibold text-[var(--foreground)]">
                    Suggested Clarification Questions
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[var(--secondary-text)]">
                    {clarifications.map((q) => (
                      <li key={q}>{q}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {Object.entries(riskFlags).some(([, active]) => active) ? (
                <div className="mt-4 flex flex-wrap gap-1.5">
                  {Object.entries(riskFlags)
                    .filter(([, active]) => active)
                    .map(([flag]) => (
                      <Badge key={flag} tone="danger">
                        {formatLabel(flag)}
                      </Badge>
                    ))}
                </div>
              ) : null}
            </Card>

            <Card
              title="Verified Evidence Audit"
              subtitle="Quotes verified verbatim against trusted inputs"
            >
              {latestQual.evidence?.items && latestQual.evidence.items.length > 0 ? (
                <ul className="space-y-2.5">
                  {latestQual.evidence.items.map((ev, idx) => (
                    <li
                      key={`${ev.field_name}-${idx}`}
                      className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--foreground)]">
                          {ev.field_name}: {ev.observed_value}
                        </span>
                        <Badge tone="primary">{ev.source_type}</Badge>
                      </div>
                      {ev.exact_quote ? (
                        <p className="mt-1.5 italic text-[var(--secondary-text)]">
                          “{ev.exact_quote}”
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  title="No verified evidence quotes"
                  description="No verbatim customer or form evidence was verified for this snapshot."
                />
              )}
            </Card>
          </div>
        ) : (
          <EmptyState
            title="No qualification snapshot yet"
            description="Run AI qualification on this lead to extract requirements, budget, timeline, and supporting evidence."
          />
        )
      ) : null}

      {activeTab === "scoring" ? (
        latestScore ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card title="Score Summary" subtitle={`Rubric: ${latestScore.rubric_version}`}>
              <div className="flex items-baseline gap-3">
                <span className="text-4xl font-bold text-[var(--foreground)]">
                  {latestScore.numerical_score}
                </span>
                <span className="text-sm text-[var(--secondary-text)]">/ 100</span>
                <ClassificationBadge category={latestScore.category} />
              </div>
              <p className="mt-3 text-sm text-[var(--foreground)]">
                {latestScore.reason}
              </p>
              <div className="mt-4 space-y-1.5 rounded-lg border border-[var(--border)] bg-[var(--background)] p-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-[var(--secondary-text)]">Scoring Confidence</span>
                  <span className="font-semibold">
                    {latestScore.confidence !== null
                      ? latestScore.confidence.toFixed(2)
                      : "N/A"}
                  </span>
                </div>
                {typeof confFactors.classification_confidence === "number" ? (
                  <div className="flex justify-between">
                    <span className="text-[var(--secondary-text)]">
                      Classification Confidence
                    </span>
                    <span className="font-semibold">
                      {confFactors.classification_confidence.toFixed(2)}
                    </span>
                  </div>
                ) : null}
                {typeof confFactors.extraction_confidence === "number" ? (
                  <div className="flex justify-between">
                    <span className="text-[var(--secondary-text)]">
                      Extraction Confidence
                    </span>
                    <span className="font-semibold">
                      {confFactors.extraction_confidence.toFixed(2)}
                    </span>
                  </div>
                ) : null}
              </div>
            </Card>

            <Card
              title="Weighted Signal Breakdown"
              subtitle="Deterministic 5-signal points (lead_scoring_v1)"
              className="lg:col-span-2"
            >
              <div className="space-y-4">
                {Object.entries(breakdown).map(([name, sig]) => {
                  const pct = sig.maximum > 0 ? (sig.points / sig.maximum) * 100 : 0;
                  return (
                    <div key={name}>
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-[var(--foreground)]">
                          {formatLabel(name)}
                        </span>
                        <span className="font-semibold text-[var(--primary)]">
                          {sig.points} / {sig.maximum}
                        </span>
                      </div>
                      <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-[#EEF0FF]">
                        <div
                          className="h-full rounded-full bg-[var(--primary)]"
                          style={{ width: `${Math.min(100, pct)}%` }}
                        />
                      </div>
                      <p className="mt-1 text-xs text-[var(--secondary-text)]">
                        {sig.reason}
                      </p>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>
        ) : (
          <EmptyState
            title="Lead has not been scored"
            description="Click 'Score & Process' once a qualification snapshot exists to compute lead_scoring_v1 signals."
          />
        )
      ) : null}

      {activeTab === "actions" ? (
        <Card
          title="Outbound Messages (Simulated)"
          subtitle="All automated drafts are persisted idempotently with SIMULATION_MODE notice"
        >
          {outbound.length === 0 ? (
            <EmptyState
              title="No outbound messages recorded"
              description="Cold parked leads, opted-out accounts, and pending human handovers suppress automated outreach."
            />
          ) : (
            <div className="space-y-3">
              {outbound.map((msg) => (
                <div
                  key={msg.id}
                  className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-semibold">
                      <Send className="h-3.5 w-3.5 text-[var(--primary)]" />
                      {formatLabel(msg.message_type)} ({msg.channel})
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={msg.delivery_status} />
                      <span className="text-xs text-[var(--secondary-text)]">
                        {formatDateTime(msg.created_at)}
                      </span>
                    </div>
                  </div>
                  <p className="mt-2.5 text-sm text-[var(--foreground)]">
                    {msg.message_body}
                  </p>
                  <p className="mt-2 font-mono text-[11px] text-[var(--secondary-text)]">
                    Idempotency key: {msg.action_key} • No external API delivery executed
                  </p>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}

      {activeTab === "timeline" ? (
        <Card title="Audit Activity Timeline" subtitle="Immutable chronological lifecycle trail">
          {activities.length === 0 ? (
            <EmptyState
              title="No activities recorded"
              description="Lead lifecycle events will appear here."
            />
          ) : (
            <ol className="space-y-3 border-l-2 border-[var(--primary-soft)] pl-4">
              {activities.map((act) => (
                <li key={act.id} className="relative">
                  <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-[var(--primary)]" />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--foreground)]">
                      <ShieldCheck className="h-3.5 w-3.5 text-[var(--primary)]" />
                      {act.event_type}
                    </span>
                    <span className="text-xs text-[var(--secondary-text)]">
                      {formatDateTime(act.created_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-sm text-[var(--secondary-text)]">
                    {act.description}
                  </p>
                </li>
              ))}
            </ol>
          )}
        </Card>
      ) : null}
    </div>
  );
}
