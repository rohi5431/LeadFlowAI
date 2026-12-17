import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  RotateCcw,
  ShieldAlert,
  X,
} from "lucide-react";
import { ClassificationBadge } from "./Badge";
import { formatLabel } from "../utils/format";

export interface WorkflowSummary {
  webhookEventId?: number | null;
  externalEventId?: string | null;
  leadId: number;
  source: string;
  leadStatus: string;
  recordAction: string;
  isDuplicate: boolean;
  workflowStatus: string;
  qualificationId?: number | null;
  scoreId?: number | null;
  numericalScore?: number | null;
  classification?: "hot" | "warm" | "cold" | null;
  selectedRoute?: string | null;
  actionStatus?: string | null;
  humanReviewRequired?: boolean;
  handoffId?: number | null;
  handoffStatus?: string | null;
  errorSummary?: string | null;
  polling?: boolean;
  retrying?: boolean;
}

export interface ToastNotice {
  tone: "success" | "info" | "warning" | "error";
  title: string;
  description: string;
  leadId?: number;
  workflow?: WorkflowSummary;
}

const TONE_STYLES: Record<ToastNotice["tone"], string> = {
  success: "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]",
  info: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1E40AF]",
  warning: "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]",
  error: "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]",
};

export function ToastBanner({
  toast,
  onDismiss,
  onRetryWorkflow,
}: {
  toast: ToastNotice | null;
  onDismiss: () => void;
  onRetryWorkflow?: (webhookEventId: number) => void;
}) {
  if (!toast) return null;

  const wf = toast.workflow;
  const isRunning =
    wf !== undefined &&
    (wf.workflowStatus === "pending" || wf.workflowStatus === "processing");
  const isFailed = wf?.workflowStatus === "failed";
  const isAwaitingInfo = wf?.workflowStatus === "awaiting_information";
  const isCompleted = wf?.workflowStatus === "completed";

  const Icon = isRunning
    ? Loader2
    : toast.tone === "success"
      ? CheckCircle2
      : toast.tone === "info"
        ? Info
        : AlertTriangle;

  return (
    <div
      role="status"
      className={`flex items-start justify-between gap-3 rounded-xl border p-4 shadow-xs ${TONE_STYLES[toast.tone]}`}
    >
      <div className="flex min-w-0 flex-1 items-start gap-2.5">
        <Icon
          className={`mt-0.5 h-4.5 w-4.5 shrink-0 ${isRunning ? "animate-spin" : ""}`}
        />
        <div className="min-w-0 flex-1 text-xs">
          <p className="font-semibold">{toast.title}</p>
          <p className="mt-0.5 opacity-90">{toast.description}</p>

          {wf ? (
            <div className="mt-3 space-y-2.5 rounded-lg border border-current/15 bg-white/85 p-3 text-[var(--foreground)]">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[11px]">
                <span className="inline-flex items-center gap-1 font-medium text-[#047857]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Event received ({wf.source})
                </span>
                <span className="inline-flex items-center gap-1 font-medium text-[#047857]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {wf.recordAction} (#{wf.leadId})
                </span>

                {isRunning ? (
                  <span className="inline-flex items-center gap-1 font-medium text-[var(--primary)]">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Workflow {wf.workflowStatus}...
                  </span>
                ) : isFailed ? (
                  <span className="inline-flex items-center gap-1 font-medium text-[#B91C1C]">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Workflow failed
                  </span>
                ) : isAwaitingInfo ? (
                  <span className="inline-flex items-center gap-1 font-medium text-[#B45309]">
                    <Clock className="h-3.5 w-3.5" />
                    Awaiting customer information
                  </span>
                ) : isCompleted ? (
                  <span className="inline-flex items-center gap-1 font-medium text-[#047857]">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Workflow completed
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 font-medium text-[var(--secondary-text)]">
                    <Clock className="h-3.5 w-3.5" />
                    Status: {formatLabel(wf.workflowStatus)}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 gap-2 border-t border-[var(--border)] pt-2 text-[11px] sm:grid-cols-4">
                <div>
                  <span className="text-[var(--secondary-text)]">Qualification</span>
                  <div className="mt-0.5 font-medium">
                    {wf.qualificationId
                      ? `Snapshot #${wf.qualificationId}`
                      : isRunning
                        ? "Extracting..."
                        : isFailed
                          ? "Failed"
                          : "Pending"}
                  </div>
                </div>

                <div>
                  <span className="text-[var(--secondary-text)]">Score & Tier</span>
                  <div className="mt-0.5 flex items-center gap-1.5 font-medium">
                    {wf.numericalScore !== null && wf.numericalScore !== undefined ? (
                      <>
                        <span>{wf.numericalScore}/100</span>
                        <ClassificationBadge category={wf.classification} />
                      </>
                    ) : isAwaitingInfo ? (
                      <span className="text-[var(--secondary-text)]">
                        Deferred (clarification)
                      </span>
                    ) : isRunning ? (
                      <span className="text-[var(--secondary-text)]">Evaluating...</span>
                    ) : (
                      <span className="text-[var(--secondary-text)]">—</span>
                    )}
                  </div>
                </div>

                <div>
                  <span className="text-[var(--secondary-text)]">Selected Route</span>
                  <div className="mt-0.5 font-medium">
                    {wf.selectedRoute ? formatLabel(wf.selectedRoute) : "—"}
                  </div>
                </div>

                <div>
                  <span className="text-[var(--secondary-text)]">Action / Status</span>
                  <div className="mt-0.5 font-medium">
                    {wf.actionStatus
                      ? `${formatLabel(wf.actionStatus)} (${formatLabel(wf.leadStatus)})`
                      : formatLabel(wf.leadStatus)}
                  </div>
                </div>
              </div>

              {wf.humanReviewRequired ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-[11px] text-[#92400E]">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                    Human Review Required
                    {wf.handoffId ? ` (Ticket #${wf.handoffId} · ${wf.handoffStatus ?? "pending"})` : ""}
                  </span>
                  <Link to="/review" className="font-semibold underline hover:opacity-80">
                    Open Review Queue →
                  </Link>
                </div>
              ) : null}

              {isFailed && wf.errorSummary ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-[11px] text-[#991B1B]">
                  <span>{wf.errorSummary}</span>
                  {onRetryWorkflow && wf.webhookEventId ? (
                    <button
                      type="button"
                      disabled={wf.retrying}
                      onClick={() => onRetryWorkflow(wf.webhookEventId!)}
                      className="inline-flex items-center gap-1 rounded border border-[#FECACA] bg-white px-2 py-0.5 font-semibold text-[#991B1B] hover:bg-[#FEE2E2] disabled:opacity-50"
                    >
                      <RotateCcw className={`h-3 w-3 ${wf.retrying ? "animate-spin" : ""}`} />
                      {wf.retrying ? "Retrying..." : "Retry Workflow"}
                    </button>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : null}

          {toast.leadId ? (
            <Link
              to={`/leads/${toast.leadId}`}
              className="mt-2 inline-block font-semibold underline hover:opacity-80"
            >
              Open Lead #{toast.leadId} →
            </Link>
          ) : null}
        </div>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="rounded p-1 opacity-70 hover:opacity-100"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
