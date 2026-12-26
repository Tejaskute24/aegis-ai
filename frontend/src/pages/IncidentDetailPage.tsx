import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileText,
  MapPin,
  Pencil,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api, ApiError } from "../lib/api";
import {
  NoProtocolNotice,
  SeverityBadge,
  ShortageBanner,
  VerificationBadge,
} from "../components/Badges";
import type { IncidentDetail, PlanContent } from "../types/api";

type TabId = "overview" | "evidence" | "plan" | "timeline";

export function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { token, role } = useAuth();
  const [detail, setDetail] = useState<IncidentDetail | null>(null);
  const [tab, setTab] = useState<TabId>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [editing, setEditing] = useState(false);
  const [editJson, setEditJson] = useState("");

  const load = useCallback(async () => {
    if (!token || !id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getIncident(token, id);
      setDetail(res);
      if (res.plan) {
        setEditJson(JSON.stringify(res.plan.plan, null, 2));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incident.");
    } finally {
      setLoading(false);
    }
  }, [token, id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleGeneratePlan() {
    if (!token || !id) return;
    setBusy(true);
    setNotice(null);
    try {
      await api.generatePlan(token, id);
      setNotice("Draft emergency plan generated (pending commander approval).");
      await load();
      setTab("plan");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not generate plan.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePlanAction(action: "approve" | "reject") {
    if (!token || !detail?.plan) return;
    setBusy(true);
    setNotice(null);
    try {
      await api.patchPlan(token, detail.plan.id, { action });
      setNotice(`Plan ${action === "approve" ? "approved" : "rejected"}.`);
      await load();
    } catch (err) {
      setNotice(
        err instanceof ApiError && err.status === 403
          ? "Commander role required."
          : err instanceof Error
            ? err.message
            : "Action failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveEdit() {
    if (!token || !detail?.plan) return;
    setBusy(true);
    setNotice(null);
    try {
      const parsed = JSON.parse(editJson) as PlanContent;
      await api.patchPlan(token, detail.plan.id, {
        action: "edit",
        plan: parsed,
        note: "Edited from command console",
      });
      setEditing(false);
      setNotice("Plan edits saved. Commander approval is still required.");
      await load();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Invalid plan JSON or grounding rejected.");
    } finally {
      setBusy(false);
    }
  }

  async function handleResolve() {
    if (!token || !detail) return;
    setBusy(true);
    setNotice(null);
    try {
      await api.updateIncidentStatus(token, detail.incident.id, "resolved", "Resolved via UI");
      setNotice("Incident marked resolved. Reserved resources released.");
      await load();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not resolve incident.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="p-8 text-center text-sm text-slate-400">Loading incident...</div>;
  }
  if (error || !detail) {
    return (
      <div className="glass-panel rounded-2xl p-6 text-center">
        <p className="text-sm text-[#ff505d]">{error || "Incident not found."}</p>
        <Link to="/dashboard" className="mt-4 inline-block text-xs text-[#4da3ff] hover:underline">
          ← Back to Dashboard
        </Link>
      </div>
    );
  }

  const { incident, events, plan, citations } = detail;
  const peoplePct = Math.min(100, Math.round((incident.people_at_risk / 50) * 100) || 40);
  const infraPct = Math.min(100, incident.severity * 18);
  const envPct = Math.min(100, incident.triage_severity * 16);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/dashboard"
          className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Dashboard
        </Link>
        <div className="flex items-center gap-2">
          {role === "commander" && incident.status !== "resolved" && (
            <button
              disabled={busy}
              onClick={() => void handleResolve()}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-[#1ddc97]/60 hover:text-[#1ddc97]"
            >
              Mark Resolved
            </button>
          )}
          <button
            disabled={busy || role !== "commander"}
            onClick={() => void handleGeneratePlan()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#f5b841] px-4 py-1.5 text-xs font-bold text-slate-950 hover:bg-[#ffd166] disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" /> Generate Plan
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-[#4da3ff]/40 bg-[#1c6fe8]/10 px-4 py-2.5 text-xs text-slate-200">
          {notice}
        </div>
      )}

      {/* Header card */}
      <div className="glass-panel rounded-2xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <SeverityBadge severity={incident.triage_severity} showLabel />
            <VerificationBadge status={incident.verification} />
            <span className="rounded-full border border-slate-700 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-slate-300">
              {incident.status}
            </span>
          </div>
          <span className="text-xs text-slate-400">
            ID: {incident.id.slice(0, 8)}...
          </span>
        </div>

        <h1 className="mt-3 text-2xl font-extrabold capitalize text-white">
          {incident.hazard_type.replace(/_/g, " ")}
        </h1>
        <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-400">
          <MapPin className="h-4 w-4 text-[#4da3ff]" />
          {incident.location_name || "Mumbai"} ·{" "}
          {new Date(incident.latest_event_at).toLocaleString()}
        </p>

        {/* Tabs */}
        <div className="mt-5 flex gap-6 border-b border-slate-800">
          {(["overview", "evidence", "plan", "timeline"] as TabId[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`border-b-2 pb-2.5 text-sm font-semibold capitalize transition ${
                tab === t
                  ? "border-[#f5b841] text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {/* Tab Content */}
      {tab === "overview" && (
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="glass-panel space-y-5 rounded-2xl p-5">
            <h2 className="text-base font-bold text-white">Severity Breakdown</h2>
            {[
              { label: "People Risk", value: peoplePct, color: "bg-[#ff505d]" },
              { label: "Infra Risk", value: infraPct, color: "bg-[#f5b841]" },
              { label: "Environmental", value: envPct, color: "bg-[#1c6fe8]" },
            ].map((bar) => (
              <div key={bar.label} className="space-y-1.5">
                <div className="flex justify-between text-xs text-slate-300">
                  <span>{bar.label}</span>
                  <span className="font-bold">{bar.value}%</span>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-800">
                  <div className={`h-full rounded-full ${bar.color}`} style={{ width: `${bar.value}%` }} />
                </div>
              </div>
            ))}

            <div className="rounded-xl border border-slate-700/70 bg-[#0b1526] p-4">
              <div className="flex items-center gap-2 text-sm font-bold text-white">
                <CheckCircle2 className="h-4 w-4 text-[#1ddc97]" /> Verification Status
              </div>
              <p className="mt-1 text-xs text-slate-300">
                {incident.verification_reason || "Single source report awaiting corroboration."}
              </p>
            </div>
          </div>

          <div className="glass-panel space-y-4 rounded-2xl p-5">
            <h2 className="text-base font-bold text-white">Plan Overview</h2>
            {!plan ? (
              <p className="text-sm text-slate-400">
                No plan drafted yet. Click <strong>Generate Plan</strong> to draft a citation-grounded response plan.
              </p>
            ) : plan.status === "no_protocol_found" ? (
              <NoProtocolNotice />
            ) : (
              <>
                <div
                  className={`rounded-xl border p-4 ${
                    plan.status === "approved"
                      ? "border-[#1ddc97]/40 bg-[#1ddc97]/10"
                      : "border-[#f5b841]/50 bg-[#f5b841]/15"
                  }`}
                >
                  <div className="flex items-center gap-2 text-xs font-extrabold uppercase text-[#ffd166]">
                    <AlertTriangle className="h-4 w-4" />
                    {plan.status === "approved"
                      ? "Approved Plan"
                      : "AI-Drafted — Not Approved"}
                  </div>
                  <p className="mt-1 text-xs text-slate-200">{plan.plan.summary}</p>
                </div>
                <ShortageBanner shortages={plan.shortages ?? []} />
                <ol className="space-y-2.5">
                  {plan.plan.steps.map((s) => (
                    <li key={s.step} className="flex items-start gap-3 text-sm text-slate-200">
                      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#1c6fe8] text-xs font-bold text-white">
                        {s.step}
                      </span>
                      <span>{s.action}</span>
                    </li>
                  ))}
                </ol>
                <button
                  onClick={() => setTab("plan")}
                  className="text-xs font-semibold text-[#4da3ff] hover:underline"
                >
                  View Full Plan & Citations ({citations.length}) →
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {tab === "evidence" && (
        <div className="grid gap-4 md:grid-cols-2">
          {events.map((ev) => {
            const imageUrl =
              typeof ev.details?.image_url === "string" ? ev.details.image_url : null;
            return (
              <div key={ev.id} className="glass-panel rounded-2xl p-4">
                <div className="flex items-center justify-between">
                  <span className="rounded-md bg-[#1c6fe8]/20 px-2 py-0.5 text-xs font-bold uppercase text-[#4da3ff]">
                    {imageUrl ? "image" : ev.source}
                  </span>
                  <span className="text-xs text-slate-400">
                    {Math.round(ev.confidence * 100)}% confidence
                  </span>
                </div>
                {imageUrl && (
                  <a href={imageUrl} target="_blank" rel="noreferrer" className="mt-3 block">
                    <img
                      src={imageUrl}
                      alt={ev.summary || "Incident evidence"}
                      className="h-44 w-full rounded-xl border border-slate-700 object-cover"
                    />
                  </a>
                )}
                <p className="mt-2 text-sm text-slate-200">{ev.summary || "Signal captured."}</p>
                <p className="mt-2 text-[11px] text-slate-500">
                  {new Date(ev.created_at).toLocaleString()} · Hazard: {ev.hazard_type}
                </p>
              </div>
            );
          })}
        </div>
      )}

      {tab === "plan" && (
        <div className="space-y-4">
          {!plan ? (
            <div className="glass-panel rounded-2xl p-8 text-center text-sm text-slate-400">
              No plan exists yet for this incident.
            </div>
          ) : plan.status === "no_protocol_found" ? (
            <NoProtocolNotice />
          ) : (
            <div className="grid gap-5 lg:grid-cols-3">
              <div className="glass-panel space-y-4 rounded-2xl p-5 lg:col-span-2">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-bold text-white">Generated Emergency Plan</h2>
                  <span className="rounded-full bg-[#f5b841]/20 px-3 py-1 text-xs font-bold uppercase text-[#ffd166]">
                    {plan.status}
                  </span>
                </div>
                <ShortageBanner shortages={plan.shortages ?? []} />

                {editing ? (
                  <div className="space-y-3">
                    <textarea
                      value={editJson}
                      onChange={(e) => setEditJson(e.target.value)}
                      rows={12}
                      className="w-full rounded-xl border border-slate-700 bg-[#060d18] p-3 font-mono text-xs text-slate-100 focus:border-[#4da3ff] focus:outline-none"
                    />
                    <div className="flex gap-2">
                      <button
                        disabled={busy}
                        onClick={() => void handleSaveEdit()}
                        className="rounded-lg bg-[#1c6fe8] px-4 py-2 text-xs font-bold text-white"
                      >
                        Save Edits
                      </button>
                      <button
                        onClick={() => setEditing(false)}
                        className="rounded-lg border border-slate-700 px-4 py-2 text-xs text-slate-300"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <ol className="space-y-4">
                    {plan.plan.steps.map((s) => (
                      <li key={s.step} className="flex gap-3">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#1c6fe8] text-sm font-bold text-white">
                          {s.step}
                        </span>
                        <div className="flex-1">
                          <p className="text-sm font-medium text-white">{s.action}</p>
                          {s.resources.length > 0 && (
                            <p className="mt-1 text-xs text-slate-400">
                              Resources:{" "}
                              {s.resources.map((r) => `${r.quantity}× ${r.type}`).join(", ")}
                            </p>
                          )}
                        </div>
                      </li>
                    ))}
                  </ol>
                )}

                {plan.status !== "approved" && plan.status !== "rejected" && (
                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
                    <span className="text-xs font-semibold text-[#ffd166]">
                      Plan Status: Pending Approval
                    </span>
                    <div className="flex gap-2">
                      <button
                        disabled={role !== "commander"}
                        onClick={() => setEditing(true)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                      >
                        <Pencil className="h-3.5 w-3.5" /> Edit
                      </button>
                      <button
                        disabled={busy || role !== "commander"}
                        onClick={() => void handlePlanAction("reject")}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[#ff505d]/40 px-3.5 py-2 text-xs font-semibold text-[#ff505d] hover:bg-[#ff505d]/10 disabled:opacity-50"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Reject
                      </button>
                      <button
                        disabled={busy || role !== "commander"}
                        onClick={() => void handlePlanAction("approve")}
                        className="rounded-lg bg-[#f5b841] px-5 py-2 text-xs font-bold text-slate-950 hover:bg-[#ffd166] disabled:opacity-50"
                      >
                        Approve
                      </button>
                    </div>
                  </div>
                )}
              </div>

              <div className="glass-panel space-y-3 rounded-2xl p-5">
                <h3 className="flex items-center gap-2 text-sm font-bold text-white">
                  <FileText className="h-4 w-4 text-[#4da3ff]" /> Citations ({citations.length})
                </h3>
                {citations.map((c, idx) => (
                  <div key={c.chunk_id} className="rounded-xl border border-slate-800 bg-[#0b1526] p-3">
                    <div className="text-xs font-bold text-white">
                      [{idx + 1}] {c.doc_name} (Pg. {c.page})
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{c.snippet}</p>
                  </div>
                ))}
                {citations.length === 0 && (
                  <p className="text-xs text-slate-400">No protocol citations attached.</p>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "timeline" && (
        <div className="glass-panel space-y-3 rounded-2xl p-5">
          {events.map((ev) => (
            <div key={ev.id} className="flex items-start gap-3 border-l-2 border-[#1c6fe8] pl-4">
              <div>
                <div className="text-xs font-bold text-white">
                  {ev.source.toUpperCase()} · {ev.hazard_type}
                </div>
                <div className="text-xs text-slate-400">{ev.summary}</div>
                <div className="text-[10px] text-slate-500">
                  {new Date(ev.created_at).toLocaleString()}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
