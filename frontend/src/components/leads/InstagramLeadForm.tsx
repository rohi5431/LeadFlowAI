import { useState, type FormEvent } from "react";
import { Loader2, RefreshCw, RotateCcw, Webhook } from "lucide-react";
import type { InstagramWebhookPayload } from "../../types/api";
import {
  cleanOptional,
  generateEventId,
  validateOptionalEmail,
  validateOptionalPhone,
} from "./validation";

interface InstagramLeadFormProps {
  submitting: boolean;
  serverFieldErrors: Record<string, string>;
  onCancel: () => void;
  onSubmit: (payload: InstagramWebhookPayload) => Promise<void>;
}

type SampleTier = "hot" | "warm" | "cold";

interface InstagramSample {
  sender_id: string;
  username: string;
  name: string;
  email: string;
  phone: string;
  company: string;
  message: string;
}

const INSTAGRAM_SAMPLES: Record<SampleTier, InstagramSample> = {
  hot: {
    sender_id: "ig_sim_hot_401",
    username: "ananya_ops_lead",
    name: "Ananya Verma",
    email: "ananya.verma@example.com",
    phone: "+919811100401",
    company: "Verma Retail Pvt Ltd",
    message:
      "I am the operations director at Verma Retail. We need an AI WhatsApp + Instagram lead qualification agent within 2 weeks. Approved budget is 250000 INR.",
  },
  warm: {
    sender_id: "ig_sim_warm_402",
    username: "karan_mehta_co",
    name: "Karan Mehta",
    email: "karan.mehta@example.com",
    phone: "+919811100402",
    company: "Mehta Logistics",
    message:
      "Hi team, we want to automate customer support replies for our logistics desk sometime next quarter. Can you share how pricing usually works?",
  },
  cold: {
    sender_id: "ig_sim_cold_403",
    username: "dev_learner_99",
    name: "Riya Sen",
    email: "",
    phone: "",
    company: "",
    message:
      "Hey, I am a college student looking for free AI chatbot source code for my final semester assignment.",
  },
};

export function InstagramLeadForm({
  submitting,
  serverFieldErrors,
  onCancel,
  onSubmit,
}: InstagramLeadFormProps) {
  const [eventId, setEventId] = useState(() => generateEventId("ig"));
  const [senderId, setSenderId] = useState("");
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [company, setCompany] = useState("");
  const [message, setMessage] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  const mergedErrors = { ...serverFieldErrors, ...errors };

  const loadSample = (tier: SampleTier) => {
    const sample = INSTAGRAM_SAMPLES[tier];
    setEventId(generateEventId("ig"));
    setSenderId(sample.sender_id);
    setUsername(sample.username);
    setName(sample.name);
    setEmail(sample.email);
    setPhone(sample.phone);
    setCompany(sample.company);
    setMessage(sample.message);
    setErrors({});
  };

  const resetForm = () => {
    setEventId(generateEventId("ig"));
    setSenderId("");
    setUsername("");
    setName("");
    setEmail("");
    setPhone("");
    setCompany("");
    setMessage("");
    setErrors({});
  };

  const validate = (): boolean => {
    const next: Record<string, string> = {};
    if (!senderId.trim()) {
      next.sender_id = "Sender ID is required for Instagram enquiries.";
    } else if (senderId.trim().length > 255) {
      next.sender_id = "Sender ID must be 255 characters or fewer.";
    }

    if (!message.trim()) {
      next.message = "Customer message is required.";
    } else if (message.trim().length > 5000) {
      next.message = "Customer message must be 5000 characters or fewer.";
    }

    const emailErr = validateOptionalEmail(email);
    if (emailErr) next.email = emailErr;

    const phoneErr = validateOptionalPhone(phone);
    if (phoneErr) next.phone = phoneErr;

    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!validate()) return;

    const resolvedEventId = eventId.trim() || generateEventId("ig");
    setEventId(resolvedEventId);

    await onSubmit({
      event_id: resolvedEventId,
      sender_id: senderId.trim(),
      username: cleanOptional(username),
      name: cleanOptional(name),
      email: cleanOptional(email),
      phone: cleanOptional(phone),
      company: cleanOptional(company),
      message: message.trim(),
    });
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      <div className="space-y-2.5 rounded-xl border border-[var(--border)] bg-[var(--background)] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-[var(--secondary-text)]">
            Target endpoint:{" "}
            <code className="font-mono font-medium text-[var(--foreground)]">
              POST /api/v1/webhooks/instagram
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
          htmlFor="ig-event-id"
          className="block text-xs font-medium text-[var(--foreground)]"
        >
          Event ID{" "}
          <span className="text-[var(--secondary-text)]">
            (auto-generated; reuse to test webhook idempotency)
          </span>
        </label>
        <div className="mt-1 flex gap-2">
          <input
            id="ig-event-id"
            type="text"
            disabled={submitting}
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            placeholder="ig_evt_..."
            className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 font-mono text-xs focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          <button
            type="button"
            disabled={submitting}
            onClick={() => setEventId(generateEventId("ig"))}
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
            htmlFor="ig-sender-id"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Sender ID <span className="text-[#B91C1C]">*</span>
          </label>
          <input
            id="ig-sender-id"
            type="text"
            required
            disabled={submitting}
            value={senderId}
            onChange={(e) => {
              setSenderId(e.target.value);
              if (errors.sender_id) setErrors((p) => ({ ...p, sender_id: "" }));
            }}
            placeholder="ig_sim_hot_401"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.sender_id ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.sender_id}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="ig-username"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Instagram Username
          </label>
          <input
            id="ig-username"
            type="text"
            disabled={submitting}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="ananya_ops_lead"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div>
          <label
            htmlFor="ig-name"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Customer Name
          </label>
          <input
            id="ig-name"
            type="text"
            disabled={submitting}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Ananya Verma"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div>
          <label
            htmlFor="ig-email"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Email
          </label>
          <input
            id="ig-email"
            type="email"
            disabled={submitting}
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              if (errors.email) setErrors((p) => ({ ...p, email: "" }));
            }}
            placeholder="ananya.verma@example.com"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.email ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.email}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="ig-phone"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Phone
          </label>
          <input
            id="ig-phone"
            type="tel"
            disabled={submitting}
            value={phone}
            onChange={(e) => {
              setPhone(e.target.value);
              if (errors.phone) setErrors((p) => ({ ...p, phone: "" }));
            }}
            placeholder="+919811100401"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
          {mergedErrors.phone ? (
            <p className="mt-1 text-xs text-[#B91C1C]">{mergedErrors.phone}</p>
          ) : null}
        </div>

        <div>
          <label
            htmlFor="ig-company"
            className="block text-xs font-medium text-[var(--foreground)]"
          >
            Company
          </label>
          <input
            id="ig-company"
            type="text"
            disabled={submitting}
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            placeholder="Verma Retail Pvt Ltd"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm focus:border-[var(--primary)] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>
      </div>

      <div>
        <label
          htmlFor="ig-message"
          className="block text-xs font-medium text-[var(--foreground)]"
        >
          Customer Message <span className="text-[#B91C1C]">*</span>
        </label>
        <textarea
          id="ig-message"
          required
          rows={3}
          disabled={submitting}
          value={message}
          onChange={(e) => {
            setMessage(e.target.value);
            if (errors.message) setErrors((p) => ({ ...p, message: "" }));
          }}
          placeholder="Simulated Instagram DM enquiry..."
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
