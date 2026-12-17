import { useState, type FormEvent } from "react";
import { Loader2, RefreshCw, RotateCcw, Webhook } from "lucide-react";
import type { WebsiteWebhookPayload } from "../../types/api";
import {
  cleanOptional,
  generateEventId,
  validateOptionalEmail,
  validateOptionalPhone,
} from "./validation";

interface WebsiteLeadFormProps {
  submitting: boolean;
  serverFieldErrors: Record<string, string>;
  onCancel: () => void;
  onSubmit: (payload: WebsiteWebhookPayload) => Promise<void>;
}

type SampleTier = "hot" | "warm" | "cold";

interface WebsiteSample {
  name: string;
  email: string;
  phone: string;
  company: string;
  message: string;
  budget: string;
  timeline: string;
}

const WEBSITE_SAMPLES: Record<SampleTier, WebsiteSample> = {
  hot: {
    name: "Vikramaditya Joshi",
    email: "vikram.joshi@example.com",
    phone: "+919822200501",
    company: "Joshi FinServe",
    message:
      "I am the founder at Joshi FinServe and want to deploy an automated AI CRM qualification and routing workflow across our website and WhatsApp within 15 days.",
    budget: "300000",
    timeline: "Within 30 days",
  },
  warm: {
    name: "Sneha Iyer",
    email: "sneha.iyer@example.com",
    phone: "+919822200502",
    company: "Iyer Healthcare Clinic",
    message:
      "We are exploring an AI appointment intake assistant for our clinic and want to discuss implementation options for next quarter.",
    budget: "",
    timeline: "1-3 months",
  },
  cold: {
    name: "Arjun Nair",
    email: "arjun.nair@example.com",
    phone: "",
    company: "Nair Personal Blog",
    message:
      "Just browsing tools out of curiosity for a personal hobby blog, no budget or active project right now.",
    budget: "0",
    timeline: "Flexible",
  },
};

export function WebsiteLeadForm({
  submitting,
  serverFieldErrors,
  onCancel,
  onSubmit,
}: WebsiteLeadFormProps) {
  const [eventId, setEventId] = useState(() => generateEventId("web"));
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [company, setCompany] = useState("");
  const [budget, setBudget] = useState("");
  const [timeline, setTimeline] = useState("");
  const [message, setMessage] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  const mergedErrors = { ...serverFieldErrors, ...errors };

  const loadSample = (tier: SampleTier) => {
    const sample = WEBSITE_SAMPLES[tier];
    setEventId(generateEventId("web"));
    setName(sample.name);
    setEmail(sample.email);
    setPhone(sample.phone);
    setCompany(sample.company);
    setBudget(sample.budget);
    setTimeline(sample.timeline);
    setMessage(sample.message);
    setErrors({});
  };

  const resetForm = () => {
    setEventId(generateEventId("web"));
    setName("");
    setEmail("");
    setPhone("");
    setCompany("");
    setBudget("");
    setTimeline("");
    setMessage("");
    setErrors({});
  };

  const validate = (): boolean => {
    const next: Record<string, string> = {};

    if (!message.trim()) {
      next.message = "Customer message is required.";
    } else if (message.trim().length > 5000) {
      next.message = "Customer message must be 5000 characters or fewer.";
    }

    const emailErr = validateOptionalEmail(email);
    if (emailErr) next.email = emailErr;

    const phoneErr = validateOptionalPhone(phone);
    if (phoneErr) next.phone = phoneErr;

    if (budget.trim()) {
      const parsed = Number(budget.trim());
      if (!Number.isFinite(parsed) || parsed < 0) {
        next.budget = "Budget must be a valid non-negative number.";
      }
    }

    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validate()) return;

    const resolvedEventId = eventId.trim() || generateEventId("web");
    setEventId(resolvedEventId);

    await onSubmit({
      event_id: resolvedEventId,
      name: cleanOptional(name),
      email: cleanOptional(email),
      phone: cleanOptional(phone),
      company: cleanOptional(company),
      message: message.trim(),
      budget: budget.trim() ? Number(budget.trim()) : null,
      timeline: cleanOptional(timeline),
    });
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      <div className="space-y-2.5 rounded-xl border border-[var(--border)] bg-[var(--background)] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-[var(--secondary-text)]">
            Target endpoint:{" "}
            <code className="font-mono font-medium text-[var(--foreground)]">
              POST /api/v1/webhooks/website
            </code>
          </span>
          <button
            type="button"
            onClick={resetForm}
            disabled={submitting}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-white px-2.5 py-1 text-xs font-medium text-[var(--secondary-text)] hover:text-[var(--foreground)] disabled:opacity-50"
          >
            <RotateCcw className="h-3 w-3" />
            Reset Form
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => loadSample("hot")}
            disabled={submitting}
            className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#B91C1C] transition-colors hover:bg-[#FEE2E2] disabled:opacity-50"
          >
            Load Sample Hot Lead
          </button>
          <button
            type="button"
            onClick={() => loadSample("warm")}
            disabled={submitting}
            className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1 text-xs font-medium text-[#B45309] transition-colors hover:bg-[#FEF3C7] disabled:opacity-50"
          >
            Load Sample Warm Lead
          </button>
          <button
            type="button"
            onClick={() => loadSample("cold")}
            disabled={submitting}
            className="rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-2.5 py-1 text-xs font-medium text-[#1D4ED8] transition-colors hover:bg-[#DBEAFE] disabled:opacity-50"
          >
            Load Sample Cold Lead
          </button>
        </div>
      </div>

      <div>
        <label
          htmlFor="web-event-id"
          className="block text-xs font-medium text-[var(--foreground)]"
        >
          Event ID{" "}
          <span className="text-[var(--secondary-text)]">
            (auto-generated; reuse to test webhook idempotency)
          </span>
        </label>
        <div className="mt-1 flex gap-2">
          <input
            id="web-event-id"
            type="text"
            disabled={submitting}
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            placeholder="web_evt_..."
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 font-mono text-xs focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          <button
            type="button"
            disabled={submitting}
            onClick={() => setEventId(generateEventId("web"))}
            title="Generate unique Event ID"
            className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[var(--border)] bg-white px-2.5 py-2 text-xs font-medium text-[var(--secondary-text)] hover:text-[var(--foreground)] disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            New ID
          </button>
        </div>
        {mergedErrors.event_id ? (
          <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.event_id}</p>
        ) : null}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label
            htmlFor="web-name"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Customer Name
          </label>
          <input
            id="web-name"
            type="text"
            disabled={submitting}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Vikramaditya Joshi"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div>
          <label
            htmlFor="web-email"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Email
          </label>
          <input
            id="web-email"
            type="email"
            disabled={submitting}
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              if (errors.email) setErrors((p) => ({ ...p, email: "" }));
            }}
            placeholder="vikram.joshi@example.com"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.email ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.email}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="web-phone"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Phone
          </label>
          <input
            id="web-phone"
            type="tel"
            disabled={submitting}
            value={phone}
            onChange={(e) => {
              setPhone(e.target.value);
              if (errors.phone) setErrors((p) => ({ ...p, phone: "" }));
            }}
            placeholder="+919822200501"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.phone ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.phone}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="web-company"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Company
          </label>
          <input
            id="web-company"
            type="text"
            disabled={submitting}
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="Joshi FinServe"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div>
          <label
            htmlFor="web-budget"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Budget
          </label>
          <input
            id="web-budget"
            type="number"
            min="0"
            step="any"
            disabled={submitting}
            value={budget}
            onChange={(e) => {
              setBudget(e.target.value);
              if (errors.budget) setErrors((p) => ({ ...p, budget: "" }));
            }}
            placeholder="300000"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.budget ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.budget}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="web-timeline"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Timeline
          </label>
          <input
            id="web-timeline"
            type="text"
            disabled={submitting}
            value={timeline}
            onChange={(e) => setTimeline(e.target.value)}
            placeholder="Within 30 days"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>
      </div>

      <div>
        <label
          htmlFor="web-message"
          className="block text-xs font-medium text-[var(--foreground)]"
        >
          Customer Message <span className="text-[#B91C1C]">*</span>
        </label>
        <textarea
          id="web-message"
          required
          rows={3}
          disabled={submitting}
          value={message}
          onChange={(e) => {
            setMessage(e.target.value);
            if (errors.message) setErrors((p) => ({ ...p, message: "" }));
          }}
          placeholder="Simulated website contact form enquiry..."
          className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
        />
        {mergedErrors.message ? (
          <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.message}</p>
        ) : null}
      </div>

      <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-[var(--border)] pt-4">
        <button
          type="button"
          onClick={onCancel}
          disabled={submitting}
          className="rounded-lg border border-[var(--border)] bg-white px-4 py-2 text-sm font-medium text-[var(--foreground)] hover:bg-[var(--background)] disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white shadow-xs hover:bg-[var(--primary-hover)] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Simulating...
            </>
          ) : (
            <>
              <Webhook className="h-4 w-4" />
              Simulate Incoming Lead
            </>
          )}
        </button>
      </div>
    </form>
  );
}
