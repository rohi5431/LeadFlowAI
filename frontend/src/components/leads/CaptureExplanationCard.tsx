import { Info } from "lucide-react";
import { Card } from "../Card";

const FLOW_DIAGRAM = `Instagram DM ──┐
               ├── FastAPI Webhooks → Automated Lead Processing → CRM
Website Form ──┘`;

export function CaptureExplanationCard() {
  return (
    <Card>
      <div className="flex items-start gap-3">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--primary-soft)] text-[var(--primary)]">
          <Info className="h-4 w-4" />
        </div>
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <h3 className="text-sm font-semibold text-[var(--foreground)]">
              How LeadFlow AI captures leads
            </h3>
            <p className="mt-0.5 text-xs text-[var(--secondary-text)]">
              Incoming enquiries always enter through FastAPI webhooks — the simulator exercises the exact same automated backend pipeline.
            </p>
          </div>

          <pre className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--background)] px-3.5 py-2.5 font-mono text-xs leading-relaxed text-[var(--foreground)]">
            {FLOW_DIAGRAM}
          </pre>

          <ul className="grid grid-cols-1 gap-1.5 text-xs text-[var(--secondary-text)] sm:grid-cols-2">
            <li>• Real integrations send events directly to webhooks.</li>
            <li>• The simulator is only a development and demonstration tool.</li>
            <li>• CRM records are created automatically by the backend.</li>
            <li>• Qualification, scoring and routing are handled by the automation pipeline.</li>
          </ul>
        </div>
      </div>
    </Card>
  );
}
