import { Link } from "react-router-dom";
import {
  ArrowRight,
  Flame,
  Send,
  ShieldAlert,
  Snowflake,
  ThermometerSun,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../components/Card";
import { StatCard } from "../components/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import { formatDateTime, formatLabel } from "../utils/format";

const TIER_COLORS: Record<string, string> = {
  Hot: "#DC2626",
  Warm: "#D97706",
  Cold: "#2563EB",
  Unscored: "#94A3B8",
};

export function OverviewPage() {
  const { data, loading, error, reload } = useAsync(
    () => apiClient.getOverview(),
    []
  );

  if (loading) return <LoadingState message="Loading overview analytics..." />;
  if (error || !data) {
    return (
      <ErrorState
        message={error ?? "Unable to load dashboard overview."}
        onRetry={reload}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
            Pipeline Overview
          </h2>
          <p className="mt-1 text-sm text-[var(--secondary-text)]">
            Live CRM metrics across Capture, Qualification, Scoring, Routing, and Human Handover.
          </p>
        </div>
        <Link
          to="/leads"
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--primary)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--primary-hover)]"
        >
          Browse Leads
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {/* KPI Summary Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <StatCard
          label="Total Leads"
          value={data.total_leads}
          icon={Users}
          accent="primary"
        />
        <StatCard
          label="Hot Leads"
          value={data.hot_leads}
          icon={Flame}
          accent="hot"
        />
        <StatCard
          label="Warm Leads"
          value={data.warm_leads}
          icon={ThermometerSun}
          accent="warm"
        />
        <StatCard
          label="Cold Leads"
          value={data.cold_leads}
          icon={Snowflake}
          accent="cold"
        />
        <StatCard
          label="Pending Reviews"
          value={data.pending_human_reviews}
          icon={ShieldAlert}
          accent="warm"
          hint="Human handovers awaiting review"
        />
        <StatCard
          label="Actions (Simulated)"
          value={data.automated_actions_simulated}
          icon={Send}
          accent="primary"
          hint="No external messages dispatched"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card
          title="Lead Classification Distribution"
          subtitle="Latest deterministic rubric (lead_scoring_v1) tier per CRM lead"
        >
          {data.total_leads === 0 ? (
            <EmptyState
              title="No leads captured yet"
              description="Ingest an Instagram or website webhook lead to view classification counts."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.classification_distribution}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="category" tick={{ fontSize: 12, fill: "#64748B" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748B" }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {data.classification_distribution.map((entry) => (
                      <Cell
                        key={entry.category}
                        fill={TIER_COLORS[entry.category] ?? "#514BD9"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card
          title="Leads Grouped by Source"
          subtitle="Primary capture channel across deduplicated CRM records"
        >
          {data.source_distribution.length === 0 ? (
            <EmptyState
              title="No source data yet"
              description="Captured webhook events from Instagram or Website forms will appear here."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.source_distribution}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis
                    dataKey="source"
                    tickFormatter={(v) => formatLabel(String(v))}
                    tick={{ fontSize: 12, fill: "#64748B" }}
                  />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748B" }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#514BD9" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Trends & Recent Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card
          title="Capture & Qualification Trends"
          subtitle="Daily counts derived from persisted Lead and Qualification timestamps"
          className="lg:col-span-2"
        >
          {data.qualification_trends.length === 0 ? (
            <EmptyState
              title="No trend timestamps available"
              description="Lead capture and AI qualification timestamps will chart automatically once events exist."
            />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.qualification_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="date" tick={{ fontSize: 12, fill: "#64748B" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748B" }} />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="leads_captured"
                    name="Leads Captured"
                    stroke="#514BD9"
                    fill="#EEF0FF"
                    strokeWidth={2}
                  />
                  <Area
                    type="monotone"
                    dataKey="qualifications_completed"
                    name="Qualifications"
                    stroke="#047857"
                    fill="#ECFDF5"
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card
          title="Recent Lead Activity"
          subtitle="Latest persisted audit events"
          actions={
            <Link
              to="/activities"
              className="text-xs font-medium text-[var(--primary)] hover:underline"
            >
              View all
            </Link>
          }
        >
          {data.recent_activities.length === 0 ? (
            <EmptyState
              title="No recent activity"
              description="Lifecycle events will appear once leads are ingested."
            />
          ) : (
            <ul className="divide-y divide-[var(--border)]">
              {data.recent_activities.map((item) => (
                <li key={item.id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <Link
                        to={`/leads/${item.lead_id}`}
                        className="text-xs font-semibold text-[var(--foreground)] hover:text-[var(--primary)]"
                      >
                        {item.lead_name || `Lead #${item.lead_id}`}
                      </Link>
                      <p className="truncate text-xs text-[var(--secondary-text)]">
                        {item.description}
                      </p>
                    </div>
                    <span className="shrink-0 rounded bg-[#F3F4F6] px-1.5 py-0.5 text-[10px] font-medium text-[#4B5563]">
                      {item.event_type}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--secondary-text)]">
                    {formatDateTime(item.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
