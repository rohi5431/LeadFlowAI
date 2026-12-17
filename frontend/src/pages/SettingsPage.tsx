import { CheckCircle2, Lock, Server, Sliders, XCircle } from "lucide-react";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";

export function SettingsPage() {
  const settingsState = useAsync(() => apiClient.getSettings(), []);
  const readinessState = useAsync(() => apiClient.getReadiness(), []);

  if (settingsState.loading || readinessState.loading) {
    return <LoadingState message="Loading runtime configuration..." />;
  }
  if (settingsState.error || !settingsState.data) {
    return (
      <ErrorState
        message={settingsState.error ?? "Unable to load sanitized settings."}
        onRetry={settingsState.reload}
      />
    );
  }

  const s = settingsState.data;
  const ready = readinessState.data;

  const BoolPill = ({ ok, trueLabel, falseLabel }: { ok: boolean; trueLabel: string; falseLabel: string }) =>
    ok ? (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#047857]">
        <CheckCircle2 className="h-3.5 w-3.5" />
        {trueLabel}
      </span>
    ) : (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#B45309]">
        <XCircle className="h-3.5 w-3.5" />
        {falseLabel}
      </span>
    );

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
          System & Guardrail Settings
        </h2>
        <p className="mt-1 text-sm text-[var(--secondary-text)]">
          Sanitized read-only configuration from Pydantic Settings. API keys and database URLs are never exposed.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Application & Database Readiness" subtitle="Live backend service metadata">
          <dl className="divide-y divide-[var(--border)] text-sm">
            <div className="flex items-center justify-between py-2.5">
              <dt className="flex items-center gap-2 text-[var(--secondary-text)]">
                <Server className="h-4 w-4" />
                Service Name & Environment
              </dt>
              <dd className="font-medium">
                {s.app_name} v{s.app_version} ({s.app_env})
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Database Backend</dt>
              <dd className="font-mono text-xs uppercase">{s.database_backend}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Readiness Probe</dt>
              <dd>
                <Badge tone={ready?.status === "ready" ? "success" : "danger"}>
                  {ready ? `${ready.status} (${ready.database})` : "unavailable"}
                </Badge>
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Simulation Mode</dt>
              <dd>
                <BoolPill
                  ok={s.simulation_mode}
                  trueLabel="Enabled (No live external sending)"
                  falseLabel="Disabled"
                />
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="AI Qualification & Guardrail Policies" subtitle="Versioned prompts, thresholds, and rate limits">
          <dl className="divide-y divide-[var(--border)] text-sm">
            <div className="flex items-center justify-between py-2.5">
              <dt className="flex items-center gap-2 text-[var(--secondary-text)]">
                <Lock className="h-4 w-4" />
                Gemini API Credentials
              </dt>
              <dd>
                <BoolPill
                  ok={s.llm_api_key_configured}
                  trueLabel={`Configured (${s.llm_provider} / ${s.llm_model})`}
                  falseLabel="Not configured (Mock/Tests only)"
                />
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Active Qualification Prompt</dt>
              <dd className="font-mono text-xs">{s.qualification_prompt_version}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="flex items-center gap-2 text-[var(--secondary-text)]">
                <Sliders className="h-4 w-4" />
                Scoring Rubric Version
              </dt>
              <dd className="font-mono text-xs">{s.scoring_rubric_version}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Scoring Confidence Threshold</dt>
              <dd className="font-semibold">{s.scoring_confidence_threshold.toFixed(2)}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Max Automated Messages / Lead</dt>
              <dd className="font-semibold">{s.max_automated_messages_per_lead}</dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-[var(--secondary-text)]">Token Cost Pricing</dt>
              <dd>
                <BoolPill
                  ok={s.pricing_configured}
                  trueLabel="Configured"
                  falseLabel="Unconfigured (Cost omitted)"
                />
              </dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  );
}
