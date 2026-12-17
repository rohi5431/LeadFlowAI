import { Webhook } from "lucide-react";

interface AddLeadButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export function AddLeadButton({ onClick, disabled = false }: AddLeadButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="inline-flex items-center gap-2 rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-[var(--primary-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--primary)] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
    >
      <Webhook className="h-4 w-4" />
      Simulate Incoming Lead
    </button>
  );
}
