import { AlertTriangle, CheckCircle2, FileSearch, PackageX, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import type { PlanShortage, VerificationStatus } from "../types/api";

export function severityStyle(severity: number) {
  if (severity >= 5) return { bg: "bg-[#ff505d]", text: "text-white", label: "Critical" };
  if (severity === 4) return { bg: "bg-orange-500", text: "text-white", label: "High" };
  if (severity === 3) return { bg: "bg-[#ffd166]", text: "text-slate-950", label: "Moderate" };
  if (severity === 2) return { bg: "bg-[#1ddc97]", text: "text-slate-950", label: "Low" };
  return { bg: "bg-[#4da3ff]", text: "text-slate-950", label: "Minor" };
}

export function SeverityBadge({ severity, showLabel = false }: { severity: number; showLabel?: boolean }) {
  const s = severityStyle(severity);
  return (
    <span className="inline-flex items-center gap-2">
      <span
        className={`inline-flex h-8 w-8 items-center justify-center rounded-lg text-xs font-extrabold ${s.bg} ${s.text}`}
      >
        S{severity}
      </span>
      {showLabel && <span className="text-sm font-semibold text-slate-200">{s.label}</span>}
    </span>
  );
}

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  if (status === "verified") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[#1ddc97]/15 px-2.5 py-1 text-[11px] font-bold tracking-wider text-[#1ddc97] uppercase border border-[#1ddc97]/30">
        <CheckCircle2 className="h-3.5 w-3.5" /> Verified
      </span>
    );
  }
  if (status === "conflicting") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[#ff505d]/15 px-2.5 py-1 text-[11px] font-bold tracking-wider text-[#ff505d] uppercase border border-[#ff505d]/30">
        <ShieldAlert className="h-3.5 w-3.5" /> Conflicting
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-[#ffd166]/15 px-2.5 py-1 text-[11px] font-bold tracking-wider text-[#ffd166] uppercase border border-[#ffd166]/30">
      <AlertTriangle className="h-3.5 w-3.5" /> Unverified
    </span>
  );
}

export function ShortageBanner({ shortages }: { shortages: PlanShortage[] }) {
  if (!shortages.length) return null;
  const first = shortages[0];
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-[#f5b841]/50 bg-[#f5b841]/10 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-3">
        <PackageX className="mt-0.5 h-6 w-6 shrink-0 text-[#f5b841]" />
        <div>
          <h4 className="text-sm font-bold text-[#ffd166]">Resource Shortage</h4>
          <p className="text-xs text-slate-200">
            Only {first.allocated} {first.type} available (Required: {first.requested}).{" "}
            {shortages.length > 1 ? `+${shortages.length - 1} more shortage(s).` : ""}
          </p>
        </div>
      </div>
      <Link
        to="/resources"
        className="inline-flex shrink-0 items-center justify-center rounded-lg border border-[#f5b841]/50 bg-[#0b1526] px-3 py-1.5 text-xs font-semibold text-[#ffd166] hover:bg-[#f5b841]/15"
      >
        View Inventory
      </Link>
    </div>
  );
}

export function NoProtocolNotice({ onAction }: { onAction?: () => void }) {
  return (
    <div className="rounded-xl border border-[#f5b841]/40 bg-[#f5b841]/10 p-5 text-center">
      <AlertTriangle className="mx-auto mb-2 h-8 w-8 text-[#ffd166]" />
      <h4 className="text-base font-bold text-[#ffd166]">No Protocol Found</h4>
      <p className="mx-auto mt-1 max-w-md text-xs text-slate-300">
        No matching protocol was found above the similarity threshold. Please review and create a
        manual plan.
      </p>
      {onAction && (
        <button
          onClick={onAction}
          className="mt-3 rounded-lg border border-[#f5b841]/50 px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#f5b841]/20"
        >
          Search Protocols
        </button>
      )}
    </div>
  );
}

export function EmptyIncidents() {
  return (
    <div className="glass-panel flex flex-col items-center justify-center rounded-2xl p-10 text-center">
      <FileSearch className="mb-3 h-10 w-10 text-slate-400" />
      <h3 className="text-lg font-bold text-white">No Incidents Found</h3>
      <p className="mt-1 max-w-sm text-sm text-slate-400">
        Try adjusting your filters or upload new emergency audio, video, or sensor evidence.
      </p>
      <Link
        to="/upload"
        className="mt-5 rounded-lg bg-[#f5b841] px-5 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-[#ffd166]"
      >
        Upload Evidence
      </Link>
    </div>
  );
}
