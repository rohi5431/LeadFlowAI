import { useEffect, useState } from "react";
import { AlertTriangle, Globe, Instagram, X } from "lucide-react";
import { ApiClientError, apiClient } from "../../services/api";
import type {
  InstagramWebhookPayload,
  WebhookIngestionResponse,
  WebsiteWebhookPayload,
} from "../../types/api";
import { InstagramLeadForm } from "./InstagramLeadForm";
import { WebsiteLeadForm } from "./WebsiteLeadForm";
import { extractFieldErrors } from "./validation";

export type LeadSourceTab = "instagram" | "website";

interface AddLeadModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (result: WebhookIngestionResponse) => void;
}

export function AddLeadModal({ open, onClose, onSuccess }: AddLeadModalProps) {
  const [source, setSource] = useState<LeadSourceTab>("instagram");
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [conflictNotice, setConflictNotice] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!open) return;
    setApiError(null);
    setConflictNotice(null);
    setFieldErrors({});
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !submitting) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, submitting, onClose]);

  if (!open) return null;

  const handleSourceSwitch = (nextSource: LeadSourceTab) => {
    if (submitting) return;
    setSource(nextSource);
    setApiError(null);
    setConflictNotice(null);
    setFieldErrors({});
  };

  const handleApiError = (err: unknown) => {
    if (err instanceof ApiClientError) {
      if (err.status === 409) {
        setConflictNotice(
          `Identity conflict detected (HTTP 409): ${err.message}`
        );
        setApiError(null);
        setFieldErrors({});
        return;
      }
      if (err.status === 422) {
        const parsedFields = extractFieldErrors(err);
        setFieldErrors(parsedFields);
        setApiError(
          Object.keys(parsedFields).length > 0
            ? "Validation failed (HTTP 422). Please review the highlighted fields."
            : err.message
        );
        setConflictNotice(null);
        return;
      }
      setApiError(err.message);
      setConflictNotice(null);
      return;
    }

    setApiError(
      err instanceof Error ? err.message : "Failed to simulate incoming webhook."
    );
    setConflictNotice(null);
  };

  const handleInstagramSubmit = async (payload: InstagramWebhookPayload) => {
    setSubmitting(true);
    setApiError(null);
    setConflictNotice(null);
    setFieldErrors({});
    try {
      const response = await apiClient.ingestInstagramWebhook(payload);
      onSuccess(response);
    } catch (err) {
      handleApiError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleWebsiteSubmit = async (payload: WebsiteWebhookPayload) => {
    setSubmitting(true);
    setApiError(null);
    setConflictNotice(null);
    setFieldErrors({});
    try {
      const response = await apiClient.ingestWebsiteWebhook(payload);
      onSuccess(response);
    } catch (err) {
      handleApiError(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="simulate-lead-modal-title"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] shadow-xl">
        {/* Modal Header */}
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-[var(--border)] bg-[var(--surface)] px-6 py-4">
          <div>
            <h3
              id="simulate-lead-modal-title"
              className="text-lg font-semibold text-[var(--foreground)]"
            >
              Simulate Incoming Lead
            </h3>
            <p className="text-xs text-[var(--secondary-text)]">
              Submit a sample source event to test the complete automated lead processing workflow.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-[var(--secondary-text)] hover:bg-[var(--background)] hover:text-[var(--foreground)] disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-5 p-6">
          {/* Segmented Source Selector */}
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--secondary-text)]">
              Select Simulated Webhook Source
            </p>
            <div
              role="tablist"
              aria-label="Webhook source"
              className="grid grid-cols-1 gap-3 sm:grid-cols-2"
            >
              <button
                type="button"
                role="tab"
                aria-selected={source === "instagram"}
                onClick={() => handleSourceSwitch("instagram")}
                disabled={submitting}
                className={`flex flex-col items-center justify-center rounded-xl border p-4 text-center transition-all ${
                  source === "instagram"
                    ? "border-[var(--primary)] bg-[var(--primary-soft)]/50 ring-1 ring-[var(--primary)]"
                    : "border-[var(--border)] bg-[var(--surface)] hover:border-[#CBD5E1] hover:bg-[var(--background)]"
                }`}
              >
                <Instagram
                  className={`h-5 w-5 ${
                    source === "instagram"
                      ? "text-[var(--primary)]"
                      : "text-[var(--secondary-text)]"
                  }`}
                />
                <span className="mt-1.5 text-sm font-semibold text-[var(--foreground)]">
                  Instagram DM
                </span>
                <span className="text-xs text-[var(--secondary-text)]">
                  Simulate incoming DM webhook
                </span>
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={source === "website"}
                onClick={() => handleSourceSwitch("website")}
                disabled={submitting}
                className={`flex flex-col items-center justify-center rounded-xl border p-4 text-center transition-all ${
                  source === "website"
                    ? "border-[var(--primary)] bg-[var(--primary-soft)]/50 ring-1 ring-[var(--primary)]"
                    : "border-[var(--border)] bg-[var(--surface)] hover:border-[#CBD5E1] hover:bg-[var(--background)]"
                }`}
              >
                <Globe
                  className={`h-5 w-5 ${
                    source === "website"
                      ? "text-[var(--primary)]"
                      : "text-[var(--secondary-text)]"
                  }`}
                />
                <span className="mt-1.5 text-sm font-semibold text-[var(--foreground)]">
                  Website Contact Form
                </span>
                <span className="text-xs text-[var(--secondary-text)]">
                  Simulate website enquiry webhook
                </span>
              </button>
            </div>
          </div>

          {/* Conflict / Error Banners */}
          {conflictNotice ? (
            <div className="flex items-start gap-2.5 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-3.5 text-xs text-[#92400E]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
              <div>
                <p className="font-semibold">Identity Conflict Detected (HTTP 409)</p>
                <p className="mt-0.5">{conflictNotice}</p>
              </div>
            </div>
          ) : null}

          {apiError ? (
            <div className="flex items-start gap-2.5 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-xs text-[#991B1B]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" />
              <div>
                <p className="font-semibold">Webhook Simulation Error</p>
                <p className="mt-0.5">{apiError}</p>
              </div>
            </div>
          ) : null}

          {source === "instagram" ? (
            <InstagramLeadForm
              submitting={submitting}
              serverFieldErrors={fieldErrors}
              onCancel={onClose}
              onSubmit={handleInstagramSubmit}
            />
          ) : (
            <WebsiteLeadForm
              submitting={submitting}
              serverFieldErrors={fieldErrors}
              onCancel={onClose}
              onSubmit={handleWebsiteSubmit}
            />
          )}
        </div>
      </div>
    </div>
  );
}
