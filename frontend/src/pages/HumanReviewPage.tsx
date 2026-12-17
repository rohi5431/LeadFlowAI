import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, ExternalLink, ShieldAlert } from "lucide-react";
import { StatusBadge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import type { HumanHandoffItem } from "../types/api";
import { formatDateTime, formatLabel } from "../utils/format";

export function HumanReviewPage() {
  const [statusFilter, setStatusFilter] = useState("pending");
  const [selected, setSelected] = useState<HumanHandoffItem | null>(null);
  const [reviewerId, setReviewerId] = useState("sales_manager_1");
  const [resolutionReason, setResolutionReason] = useState("");
  const [targetStatus, setTargetStatus] = useState("qualifying");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);

  const { data, loading, error, reload } = useAsync(
    () =>
      apiClient.getReviewQueue({
        status: statusFilter,
        limit: 50,
        offset: 0,
      }),
    [statusFilter]
  );

  const handleResolve = async (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    if (!reviewerId.trim() || !resolutionReason.trim()) {
      setSubmitError("Reviewer ID and resolution reason are required.");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(null);
    try {
      await apiClient.resolveHandoff(selected.id, {
        reviewer_id: reviewerId.trim(),
        resolution_reason: resolutionReason.trim(),
        target_status: targetStatus || undefined,
      });
      setSubmitSuccess(`Handover #${selected.id} resolved explicitly by ${reviewerId.trim()}.`);
      setSelected(null);
      setResolutionReason("");
      reload();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Resolution failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
            Human Review & Sensitive Escalations
          </h2>
          <p className="mt-1 text-sm text-[var(--secondary-text)]">
            Sensitive cases, conflicts, and low-confidence leads require explicit reviewer inspection before resolution.
          </p>
        </div>

        <select
          aria-label="Filter review tickets by status"
          value={statusFilter}
          onChange={(e) => {
            setSelected(null);
            setStatusFilter(e.target.value);
          }}
          className="rounded-lg border border-[var(--border)] bg-white px-3 py-2 text-sm focus:border-[var(--primary)] focus:outline-none"
        >
          <option value="pending">Pending Review</option>
          <option value="resolved">Resolved</option>
          <option value="all">All Tickets</option>
        </select>
      </div>

      {submitSuccess ? (
        <div className="flex items-center gap-2 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] px-4 py-2.5 text-xs font-medium text-[#047857]">
          <CheckCircle2 className="h-4 w-4" />
          {submitSuccess}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2" title="Handover Queue">
          {loading ? (
            <LoadingState message="Loading review queue..." />
          ) : error ? (
            <ErrorState message={error} onRetry={reload} />
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No handovers in this view"
              description="Sensitive complaints, legal threats, source conflicts, and low-confidence leads appear here."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] text-xs font-semibold uppercase tracking-wide text-[var(--secondary-text)]">
                    <th className="py-3 pr-3">Lead</th>
                    <th className="py-3 pr-3">Reason</th>
                    <th className="py-3 pr-3">Status</th>
                    <th className="py-3 pr-3">Assigned</th>
                    <th className="py-3 pr-3">Created</th>
                    <th className="py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {data.items.map((ticket) => (
                    <tr
                      key={ticket.id}
                      className={`transition-colors hover:bg-[var(--background)] ${
                        selected?.id === ticket.id ? "bg-[var(--primary-soft)]/50" : ""
                      }`}
                    >
                      <td className="py-3 pr-3">
                        <Link
                          to={`/leads/${ticket.lead_id}`}
                          className="inline-flex items-center gap-1 font-medium text-[var(--primary)] hover:underline"
                        >
                          {ticket.lead_name || `Lead #${ticket.lead_id}`}
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                        {ticket.lead_company ? (
                          <div className="text-xs text-[var(--secondary-text)]">
                            {ticket.lead_company}
                          </div>
                        ) : null}
                      </td>
                      <td className="py-3 pr-3 text-xs font-medium text-[var(--foreground)]">
                        {formatLabel(ticket.reason)}
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={ticket.status} />
                      </td>
                      <td className="py-3 pr-3 text-xs text-[var(--secondary-text)]">
                        {ticket.assigned_to || "Unassigned"}
                      </td>
                      <td className="whitespace-nowrap py-3 pr-3 text-xs text-[var(--secondary-text)]">
                        {formatDateTime(ticket.created_at)}
                      </td>
                      <td className="py-3 text-right">
                        <button
                          type="button"
                          onClick={() => {
                            setSelected(ticket);
                            setSubmitError(null);
                          }}
                          className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 text-xs font-medium text-[var(--foreground)] hover:border-[var(--primary)] hover:text-[var(--primary)]"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card
          title="Handover Inspection & Resolution"
          subtitle="Explicit reviewer decision required"
        >
          {!selected ? (
            <EmptyState
              title="Select a ticket"
              description="Click Inspect on any handover row to view its score context and enter a resolution decision."
            />
          ) : (
            <div className="space-y-4">
              <div className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-3.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--foreground)]">
                    <ShieldAlert className="h-3.5 w-3.5 text-[#B45309]" />
                    Ticket #{selected.id} • Lead #{selected.lead_id}
                  </span>
                  <StatusBadge status={selected.status} />
                </div>
                <p className="mt-2 text-[var(--secondary-text)]">
                  Reason:{" "}
                  <span className="font-medium text-[var(--foreground)]">
                    {formatLabel(selected.reason)}
                  </span>
                </p>
                {selected.lead_email ? (
                  <p className="mt-1 text-[var(--secondary-text)]">
                    Email: <span className="font-mono">{selected.lead_email}</span>
                  </p>
                ) : null}
                <div className="mt-2 border-t border-[var(--border)] pt-2">
                  <p className="font-medium text-[var(--foreground)]">
                    Persisted Context Snapshot
                  </p>
                  <pre className="mt-1 max-h-40 overflow-auto rounded bg-white p-2 text-[11px] text-[var(--secondary-text)]">
                    {JSON.stringify(selected.context_snapshot, null, 2)}
                  </pre>
                </div>
              </div>

              {selected.status === "resolved" ? (
                <div className="rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] p-3 text-xs text-[#047857]">
                  <p className="font-semibold">
                    Resolved by {selected.resolved_by || "Unknown"}
                  </p>
                  <p className="mt-1">{selected.resolution_note}</p>
                </div>
              ) : (
                <form onSubmit={handleResolve} className="space-y-3">
                  <div>
                    <label
                      htmlFor="reviewer-id"
                      className="block text-xs font-medium text-[var(--foreground)]"
                    >
                      Reviewer ID / Name
                    </label>
                    <input
                      id="reviewer-id"
                      type="text"
                      required
                      value={reviewerId}
                      onChange={(e) => setReviewerId(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="target-status"
                      className="block text-xs font-medium text-[var(--foreground)]"
                    >
                      Target Lead Status
                    </label>
                    <select
                      id="target-status"
                      value={targetStatus}
                      onChange={(e) => setTargetStatus(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
                    >
                      <option value="qualifying">Qualifying (Resume Pipeline)</option>
                      <option value="closed">Closed</option>
                      <option value="opted_out">Opted Out</option>
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="resolution-reason"
                      className="block text-xs font-medium text-[var(--foreground)]"
                    >
                      Resolution Note (Required)
                    </label>
                    <textarea
                      id="resolution-reason"
                      required
                      rows={3}
                      value={resolutionReason}
                      onChange={(e) => setResolutionReason(e.target.value)}
                      placeholder="Document why this escalation is resolved..."
                      className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
                    />
                  </div>

                  {submitError ? (
                    <p className="text-xs font-medium text-[#B91C1C]">{submitError}</p>
                  ) : null}

                  <button
                    type="submit"
                    disabled={submitting}
                    className="w-full rounded-lg bg-[var(--primary)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--primary-hover)] disabled:opacity-50"
                  >
                    {submitting ? "Resolving..." : "Confirm & Resolve Handover"}
                  </button>
                </form>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
