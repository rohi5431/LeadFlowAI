import type { ReactNode } from "react";

interface BadgeProps {
  children: ReactNode;
  tone?: "primary" | "hot" | "warm" | "cold" | "success" | "danger" | "neutral";
}

const TONE_CLASSES: Record<NonNullable<BadgeProps["tone"]>, string> = {
  primary: "bg-[#EEF0FF] text-[#514BD9] border-[#D8DCFF]",
  hot: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
  warm: "bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]",
  cold: "bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]",
  success: "bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]",
  danger: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
  neutral: "bg-[#F3F4F6] text-[#4B5563] border-[#E5E7EB]",
};

export function Badge({ children, tone = "neutral" }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}

export function ClassificationBadge({
  category,
}: {
  category: string | null | undefined;
}) {
  if (!category) return <Badge tone="neutral">Unscored</Badge>;
  const normalized = category.toLowerCase();
  if (normalized === "hot") return <Badge tone="hot">Hot</Badge>;
  if (normalized === "warm") return <Badge tone="warm">Warm</Badge>;
  if (normalized === "cold") return <Badge tone="cold">Cold</Badge>;
  return <Badge tone="neutral">{category}</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  if (s === "follow_up_sent" || s === "resolved" || s === "simulated") {
    return <Badge tone="success">{status.replace(/_/g, " ")}</Badge>;
  }
  if (s === "handed_over" || s === "pending" || s === "in_review") {
    return <Badge tone="warm">{status.replace(/_/g, " ")}</Badge>;
  }
  if (s === "opted_out" || s === "failed") {
    return <Badge tone="danger">{status.replace(/_/g, " ")}</Badge>;
  }
  if (s === "scored" || s === "qualifying") {
    return <Badge tone="primary">{status.replace(/_/g, " ")}</Badge>;
  }
  return <Badge tone="neutral">{status.replace(/_/g, " ")}</Badge>;
}
