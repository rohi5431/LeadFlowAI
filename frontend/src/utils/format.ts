export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatBudget(
  amount: string | null | undefined,
  currency: string | null | undefined
): string {
  if (!amount) return "Unknown";
  const numeric = Number(amount);
  const formatted = Number.isFinite(numeric)
    ? numeric.toLocaleString()
    : amount;
  return currency ? `${formatted} ${currency}` : formatted;
}

export function formatPercent(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined) return "N/A";
  return `${(ratio * 100).toFixed(2)}%`;
}

export function formatLabel(raw: string | null | undefined): string {
  if (!raw) return "Unknown";
  return raw
    .replace(/[._]/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}
