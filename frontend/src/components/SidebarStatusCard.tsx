import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import type {
  DashboardOverviewResponse,
  ReadinessResponse,
  SanitizedSettingsResponse,
} from "../types/api";

interface SidebarStatusCardProps {
  overview: DashboardOverviewResponse | null;
  settings: SanitizedSettingsResponse | null;
  readiness: ReadinessResponse | null;
  onNavigate?: () => void;
}

export function SidebarStatusCard({
  overview,
  settings,
  readiness,
  onNavigate,
}: SidebarStatusCardProps) {
  const isReady = readiness?.status === "ready";
  const keyConfigured = settings?.llm_api_key_configured ?? false;
  const simulationMode = settings?.simulation_mode ?? true;
  const unscoredCount = overview?.unscored_leads ?? 0;

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 shadow-xs">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span
            className={`h-2 w-2 shrink-0 rounded-full ${
              isReady
                ? keyConfigured
                  ? "bg-emerald-500"
                  : "bg-amber-500"
                : "bg-slate-300"
            }`}
            aria-hidden="true"
          />
          <span className="whitespace-nowrap text-xs font-semibold text-[var(--foreground)]">
            {isReady ? "System Ready" : "Connecting..."}
          </span>
        </div>

        <span
          className={`shrink-0 whitespace-nowrap rounded-full border px-2 py-0.5 text-[10px] font-medium ${
            simulationMode
              ? "border-[#D8DCFF] bg-[var(--primary-soft)] text-[var(--primary)]"
              : "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
          }`}
        >
          {simulationMode ? "Safe Mode" : "Live"}
        </span>
      </div>

      <p className="mt-1.5 truncate font-mono text-[11px] text-[var(--secondary-text)]">
        {settings
          ? keyConfigured
            ? settings.llm_model
            : "Gemini API key missing"
          : "Loading runtime..."}
      </p>

      {unscoredCount > 0 ? (
        <Link
          to="/leads?classification=unscored"
          onClick={onNavigate}
          className="mt-2.5 flex items-center justify-between rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-800 transition-colors hover:bg-amber-100"
        >
          <span>
            {unscoredCount} unscored {unscoredCount === 1 ? "lead" : "leads"}
          </span>
          <ArrowUpRight className="h-3.5 w-3.5 shrink-0" />
        </Link>
      ) : null}
    </div>
  );
}
