import type { ApiClientError } from "../../services/api";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_ALLOWED_RE = /^\+?[\d\s().-]+$/;

export function generateEventId(prefix: "ig" | "web"): string {
  const ts = Date.now().toString(36);
  const rand = Math.random().toString(36).slice(2, 6);
  return `${prefix}_evt_${ts}_${rand}`;
}

export function cleanOptional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

export function validateOptionalEmail(value: string): string | null {
  const cleaned = value.trim();
  if (!cleaned) return null;
  if (!EMAIL_RE.test(cleaned)) {
    return "Enter a valid email address (for example, rahul@example.com).";
  }
  return null;
}

export function validateOptionalPhone(value: string): string | null {
  const cleaned = value.trim();
  if (!cleaned) return null;
  if (!PHONE_ALLOWED_RE.test(cleaned)) {
    return "Phone number contains invalid characters.";
  }
  const digitCount = cleaned.replace(/\D/g, "").length;
  if (digitCount < 7 || digitCount > 15) {
    return "Phone number must contain between 7 and 15 digits.";
  }
  if (cleaned.length > 50) {
    return "Phone number must be 50 characters or fewer.";
  }
  return null;
}

export function extractFieldErrors(
  err: ApiClientError
): Record<string, string> {
  const out: Record<string, string> = {};
  for (const item of err.details) {
    const loc = item.loc ?? [];
    const field = loc.length > 0 ? String(loc[loc.length - 1]) : "";
    if (field && item.msg && !out[field]) {
      out[field] = item.msg;
    }
  }
  return out;
}
