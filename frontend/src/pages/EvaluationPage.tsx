import { useState } from "react";
import { AlertCircle, CheckCircle2, Info, Sparkles } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/StateViews";
import { useAsync } from "../hooks/useAsync";
import { apiClient } from "../services/api";
import { formatLabel, formatPercent } from "../utils/format";

function ConfusionGrid({
  title,
  matrix,
}: {
  title: string;
  matrix: number[][];
}) {
  const labels = ["Hot", "Warm", "Cold"];
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-4">
      <h4 className="mb-3 text-xs font-semibold uppercase tracking-wide text-[var(--foreground)]">
        {title}
      </h4>
      <table className="w-full border-collapse text-center text-xs">
        <thead>
          <tr className="text-[var(--secondary-text)]">
            <th className="py-1.5 text-left">Actual \ Pred</th>
            {labels.map((lbl) => (
              <th key={lbl} className="py-1.5 font-semibold">
                {lbl}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border)]">
          {labels.map((rowLabel, rIdx) => (
            <tr key={rowLabel}>
              <td className="py-2 text-left font-semibold text-[var(--foreground)]">
                {rowLabel}
              </td>
              {(matrix[rIdx] ?? [0, 0, 0]).map((val, cIdx) => (
                <td key={`${rIdx}-${cIdx}`} className="py-1.5">
                  <span
                    className={`inline-flex h-7 w-10 items-center justify-center rounded font-semibold ${
                      rIdx === cIdx
                        ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                        : val > 0
                          ? "bg-[#FEF2F2] text-[#B91C1C]"
                          : "bg-white text-[var(--secondary-text)]"
                    }`}
                  >
                    {val}
                  </span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EvaluationPage() {
  const [failurePromptTab, setFailurePromptTab] = useState<"v1" | "v2">("v2");
  const { data, loading, error, reload } = useAsync(
    () => apiClient.getEvaluationReports(),
    []
  );

  if (loading) return <LoadingState message="Loading evaluation artifacts..." />;
  if (error || !data) {
    return (
      <ErrorState
        message={error ?? "Unable to load evaluation reports."}
        onRetry={reload}
      />
    );
  }

  if (!data.available || !data.comparison) {
    return (
      <EmptyState
        title="No evaluation artifacts generated yet"
        description="Run `python -m evaluation.run_all --mode mock` (or `--mode live` with LLM_API_KEY) to populate verified Phase 5/6 evaluation reports."
      />
    );
  }

  const { comparison, dataset_summary, v1_failures, v2_failures } = data;
  const v1 = comparison.v1_metrics;
  const v2 = comparison.v2_metrics;
  const isMock = data.evaluation_mode !== "live";
  const activeFailures = failurePromptTab === "v1" ? v1_failures : v2_failures;

  const chartData = [
    {
      metric: "Event Acc.",
      V1: Number((v1.classification.overall_accuracy * 100).toFixed(2)),
      V2: Number((v2.classification.overall_accuracy * 100).toFixed(2)),
    },
    {
      metric: "Hot Recall",
      V1: Number((v1.classification.hot_recall * 100).toFixed(2)),
      V2: Number((v2.classification.hot_recall * 100).toFixed(2)),
    },
    {
      metric: "Extraction",
      V1: Number((v1.extraction.overall_extraction_accuracy * 100).toFixed(2)),
      V2: Number((v2.extraction.overall_extraction_accuracy * 100).toFixed(2)),
    },
    {
      metric: "Routing",
      V1: Number((v1.routing.routing_correctness * 100).toFixed(2)),
      V2: Number((v2.routing.routing_correctness * 100).toFixed(2)),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-2xl font-semibold tracking-tight text-[var(--foreground)]">
              Evaluation & Prompt Benchmarks
            </h2>
            <Badge tone={isMock ? "warm" : "success"}>
              {isMock ? "MOCK EVALUATION" : "LIVE GEMINI EVALUATION"}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-[var(--secondary-text)]">
            Verified metrics loaded directly from persisted evaluation JSON artifacts under{" "}
            <code className="rounded bg-[#F3F4F6] px-1.5 py-0.5 text-xs">
              evaluation/reports/
            </code>
            .
          </p>
        </div>
      </div>

      {/* Explicit Mode Transparency Notice */}
      <div
        className={`flex items-start gap-3 rounded-xl border p-4 text-xs ${
          isMock
            ? "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
            : "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
        }`}
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="font-semibold">
            {isMock
              ? "MOCK EVALUATION MODE — Simulated Provider Verification Only"
              : "LIVE GEMINI EVALUATION MODE"}
          </p>
          <p className="mt-0.5">
            {isMock
              ? `These results measure deterministic pipeline integration (` +
                `${v1.manifest.model_name} vs ${v2.manifest.model_name}) and are NOT live Gemini LLM metrics. Live Gemini verification status: ${formatLabel(data.live_evaluation_status)}.`
              : `Executed against configured Gemini model (${v2.manifest.model_name}).`}
          </p>
        </div>
      </div>

      {/* Live Gemini Sample Verification Card when live_verification.json exists */}
      {data.live_verification ? (
        <Card
          title="Live Gemini Verification (Controlled Sample)"
          subtitle={`Model: ${data.live_verification.model_name} • Cases: ${data.live_verification.case_ids.join(", ")}`}
          actions={<Badge tone="success">LIVE GEMINI EVALUATION</Badge>}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {(["v1", "v2"] as const).map((ver) => {
              const summary = data.live_verification?.versions?.[ver];
              if (!summary) return null;
              return (
                <div
                  key={ver}
                  className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-3.5 text-xs"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-semibold text-[var(--foreground)]">
                      Prompt {ver.toUpperCase()} ({summary.model_name})
                    </span>
                    <Badge tone="primary">
                      {summary.successful_cases}/{summary.total_cases} passed
                    </Badge>
                  </div>
                  <dl className="space-y-1.5">
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Classification Accuracy</dt>
                      <dd className="font-semibold">{formatPercent(summary.classification_accuracy)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Routing Correctness</dt>
                      <dd className="font-semibold">{formatPercent(summary.routing_correctness)}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Verified / Rejected Evidence</dt>
                      <dd className="font-mono">
                        {summary.verified_evidence_total} / {summary.rejected_evidence_total}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Tokens (Input / Output)</dt>
                      <dd className="font-mono">
                        {summary.total_input_tokens.toLocaleString()} /{" "}
                        {summary.total_output_tokens.toLocaleString()}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Mean LLM Latency</dt>
                      <dd className="font-mono">{summary.mean_qualification_latency_ms} ms</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--secondary-text)]">Estimated Cost</dt>
                      <dd className="text-[#B45309]">
                        {summary.estimated_total_cost_usd !== null
                          ? `USD ${summary.estimated_total_cost_usd.toFixed(6)}`
                          : `Unavailable (${summary.cost_status})`}
                      </dd>
                    </div>
                  </dl>
                </div>
              );
            })}
          </div>
        </Card>
      ) : null}

      {/* Dataset & Recommendation */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Synthetic Dataset Summary" subtitle={`Version ${dataset_summary.dataset_version ?? "1.0.0"}`}>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Total Webhook Events</dt>
              <dd className="font-semibold">{dataset_summary.total_cases ?? v2.manifest.total_cases}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Unique Canonical Leads</dt>
              <dd className="font-semibold">
                {dataset_summary.unique_canonical_leads ??
                  v2.classification.canonical_lead_level?.evaluated_count ??
                  33}
              </dd>
            </div>
            {Object.entries(dataset_summary.category_counts ?? {}).map(([cat, cnt]) => (
              <div key={cat} className="flex justify-between">
                <dt className="text-[var(--secondary-text)]">{formatLabel(cat)}</dt>
                <dd className="font-mono">{cnt}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card
          title="Prompt V1 vs V2 Comparison Chart"
          subtitle={comparison.recommendation_rationale}
          className="lg:col-span-2"
        >
          <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="primary">
              <Sparkles className="mr-1 h-3 w-3" />
              Recommended: Prompt {comparison.recommended_prompt.toUpperCase()}
            </Badge>
            <span className="text-[var(--secondary-text)]">
              Rubric: {v2.manifest.rubric_version}
            </span>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="metric" tick={{ fontSize: 12, fill: "#64748B" }} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => `${val}%`} />
                <Legend />
                <Bar dataKey="V1" name="Prompt V1" fill="#94A3B8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="V2" name="Prompt V2" fill="#514BD9" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Metrics Comparison Table + Reliability / Cost */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Prompt V1 vs V2 Metrics" className="lg:col-span-2">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] uppercase tracking-wide text-[var(--secondary-text)]">
                  <th className="py-2.5 pr-3">Metric</th>
                  <th className="py-2.5 pr-3 text-right">Prompt V1</th>
                  <th className="py-2.5 text-right">Prompt V2</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {comparison.metrics_table.map((row) => (
                  <tr key={row.metric}>
                    <td className="py-2 pr-3 font-medium text-[var(--foreground)]">
                      {row.metric}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-[var(--secondary-text)]">
                      {row.prompt_v1}
                    </td>
                    <td className="py-2 text-right font-mono font-semibold text-[var(--primary)]">
                      {row.prompt_v2}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Reliability, Latency & Cost" subtitle="Database-verified invariants">
          <dl className="space-y-2.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Deduplication (V2)</dt>
              <dd className="font-semibold text-[#047857]">
                {formatPercent(v2.reliability.deduplication_correctness)} (
                {v2.reliability.actual_lead_record_count}/
                {v2.reliability.expected_lead_record_count} leads)
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Idempotency (V2)</dt>
              <dd className="font-semibold text-[#047857]">
                {formatPercent(v2.reliability.idempotency_correctness)} (
                {v2.reliability.duplicate_events_suppressed} replays suppressed)
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Incorrect Merges</dt>
              <dd className="font-semibold">{v2.reliability.incorrect_merges}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Unsafe Auto-Messages</dt>
              <dd className="font-semibold">
                {v2.routing.incorrect_automated_communication_count}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">V2 Latency (Mean / P95)</dt>
              <dd className="font-mono">
                {v2.performance_and_cost.mean_latency_ms}ms /{" "}
                {v2.performance_and_cost.p95_latency_ms}ms
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--secondary-text)]">Estimated Token Cost</dt>
              <dd className="text-right text-[#B45309]">
                {v2.performance_and_cost.average_estimated_cost_per_lead_usd !== null
                  ? `USD ${v2.performance_and_cost.average_estimated_cost_per_lead_usd.toFixed(6)}`
                  : `Unavailable (${v2.performance_and_cost.cost_status})`}
              </dd>
            </div>
          </dl>
        </Card>
      </div>

      {/* Confusion Matrices */}
      <Card
        title="Confusion Matrices (Event-Level & Canonical-Lead-Level)"
        subtitle={v2.classification.denominator_notes}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <ConfusionGrid
            title={`Prompt V1 Event (n=${v1.classification.evaluated_count})`}
            matrix={v1.classification.confusion_matrix}
          />
          <ConfusionGrid
            title={`Prompt V2 Event (n=${v2.classification.evaluated_count})`}
            matrix={v2.classification.confusion_matrix}
          />
          {v2.classification.canonical_lead_level ? (
            <ConfusionGrid
              title={`Prompt V2 Canonical (n=${v2.classification.canonical_lead_level.evaluated_count})`}
              matrix={v2.classification.canonical_lead_level.confusion_matrix}
            />
          ) : null}
        </div>
      </Card>

      {/* Failure Analysis */}
      <Card
        title="Failure Analysis"
        subtitle="Observed classification, routing, and field extraction mismatches"
        actions={
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => setFailurePromptTab("v1")}
              className={`rounded-lg px-3 py-1 text-xs font-medium ${
                failurePromptTab === "v1"
                  ? "bg-[var(--primary)] text-white"
                  : "border border-[var(--border)] bg-white text-[var(--secondary-text)]"
              }`}
            >
              V1 ({v1_failures.length})
            </button>
            <button
              type="button"
              onClick={() => setFailurePromptTab("v2")}
              className={`rounded-lg px-3 py-1 text-xs font-medium ${
                failurePromptTab === "v2"
                  ? "bg-[var(--primary)] text-white"
                  : "border border-[var(--border)] bg-white text-[var(--secondary-text)]"
              }`}
            >
              V2 ({v2_failures.length})
            </button>
          </div>
        }
      >
        {activeFailures.length === 0 ? (
          <div className="flex items-center gap-2 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] p-4 text-xs font-medium text-[#047857]">
            <CheckCircle2 className="h-4 w-4" />
            Zero failure records recorded for Prompt {failurePromptTab.toUpperCase()}.
          </div>
        ) : (
          <div className="space-y-3">
            {activeFailures.map((item, idx) => (
              <div
                key={`${item.case_id}-${item.error_type}-${idx}`}
                className="rounded-lg border border-[var(--border)] bg-[var(--background)] p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-[var(--foreground)]">
                    <AlertCircle className="h-3.5 w-3.5 text-[#B91C1C]" />
                    {item.case_id} • {formatLabel(item.error_type)}
                  </div>
                  <Badge tone="neutral">
                    {item.source} / {formatLabel(item.category)}
                  </Badge>
                </div>
                <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div className="rounded bg-white p-2">
                    <span className="font-semibold text-[var(--secondary-text)]">Expected:</span>
                    <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px]">
                      {JSON.stringify(item.expected)}
                    </pre>
                  </div>
                  <div className="rounded bg-white p-2">
                    <span className="font-semibold text-[var(--secondary-text)]">Actual:</span>
                    <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px]">
                      {JSON.stringify(item.actual)}
                    </pre>
                  </div>
                </div>
                <p className="mt-2 text-[var(--secondary-text)]">
                  Hypothesis: {item.proposed_remediation}
                </p>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
