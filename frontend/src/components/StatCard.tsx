import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  label: string;
  value: string | number;
  icon: LucideIcon;
  hint?: string;
  accent?: "primary" | "hot" | "warm" | "cold" | "neutral";
}

const ICON_TONES: Record<NonNullable<StatCardProps["accent"]>, string> = {
  primary: "bg-[#EEF0FF] text-[#514BD9]",
  hot: "bg-[#FEF2F2] text-[#DC2626]",
  warm: "bg-[#FFFBEB] text-[#D97706]",
  cold: "bg-[#EFF6FF] text-[#2563EB]",
  neutral: "bg-[#F3F4F6] text-[#4B5563]",
};

export function StatCard({
  label,
  value,
  icon: Icon,
  hint,
  accent = "primary",
}: StatCardProps) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-[var(--secondary-text)]">{label}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-[var(--foreground)]">
            {value}
          </p>
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${ICON_TONES[accent]}`}
        >
          <Icon className="h-4.5 w-4.5" />
        </div>
      </div>
      {hint ? (
        <p className="mt-2 text-xs text-[var(--secondary-text)]">{hint}</p>
      ) : null}
    </div>
  );
}
