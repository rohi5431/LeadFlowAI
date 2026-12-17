import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import { formatDateTime } from "../utils/format";

const PAGE_SIZE = 20;

export function ActivityLogsPage() {
  const [search, setSearch] = useState("");
  const [eventType, setEventType] = useState("");
  const [offset, setOffset] = useState(0);

  const { data, loading, error, reload } = useAsync(
    () =>
      apiClient.getGlobalActivities({
        limit: PAGE_SIZE,
        offset,
        search: search.trim() || undefined,
        event_type: eventType || undefined,
      }),
    [offset, search, eventType]
  );

  const total = data?.pagination.total ?? 0;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
          Audit Activity Logs
        </h2>
        <p className="mt-1 text-sm text-[var(--secondary-text)]">
          Chronological system-wide trace of capture, qualification, scoring, routing, and safety events.
        </p>
      </div>

      <Card>
        <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--secondary-text)]" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setOffset(0);
                setSearch(e.target.value);
              }}
              placeholder="Search activity description or event type..."
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] py-2 pl-9 pr-3 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by event type"
            value={eventType}
            onChange={(e) => {
              setOffset(0);
              setEventType(e.target.value);
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none"
          >
            <option value="">All Event Types</option>
            <option value="lead.created">lead.created</option>
            <option value="lead.updated">lead.updated</option>
            <option value="lead.identity_conflict">lead.identity_conflict</option>
            <option value="qualification.completed">qualification.completed</option>
            <option value="qualification.failed">qualification.failed</option>
            <option value="scoring.completed">scoring.completed</option>
            <option value="routing.selected">routing.selected</option>
            <option value="action.simulated">action.simulated</option>
            <option value="action.suppressed">action.suppressed</option>
            <option value="handoff.created">handoff.created</option>
            <option value="handoff.resolved">handoff.resolved</option>
          </select>
        </div>

        {loading ? (
          <LoadingState message="Loading activity audit trail..." />
        ) : error ? (
          <ErrorState message={error} onRetry={reload} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No audit activities found"
            description="Events appear automatically as leads flow through Capture, Qualify, Score, and Act."
          />
        ) : (
          <>
            <div className="divide-y divide-[var(--border)]">
              {data.items.map((act) => (
                <div
                  key={act.id}
                  className="flex flex-col justify-between gap-2 py-3.5 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="primary">{act.event_type}</Badge>
                      <Link
                        to={`/leads/${act.lead_id}`}
                        className="text-xs font-semibold text-[var(--foreground)] hover:text-[var(--primary)] hover:underline"
                      >
                        {act.lead_name || `Lead #${act.lead_id}`}
                      </Link>
                      {act.lead_company ? (
                        <span className="text-xs text-[var(--secondary-text)]">
                          ({act.lead_company})
                        </span>
                      ) : null}
                    </div>
                    <p className="text-sm text-[var(--foreground)]">
                      {act.description}
                    </p>
                  </div>
                  <span className="shrink-0 text-xs text-[var(--secondary-text)]">
                    {formatDateTime(act.created_at)}
                  </span>
                </div>
              ))}
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-[var(--border)] pt-4 text-xs text-[var(--secondary-text)]">
              <span>
                Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total} events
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
    </div>
  );
}
