import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  MapPin,
  Radio,
  RefreshCw,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../context/AuthContext";
import { api, ApiError } from "../lib/api";
import { IncidentMap } from "../components/IncidentMap";
import {
  EmptyIncidents,
  SeverityBadge,
  ShortageBanner,
  VerificationBadge,
} from "../components/Badges";
import type { Incident, IncidentDetail } from "../types/api";
import type { LiveEventMessage } from "../hooks/useLiveSocket";

interface DashboardPageProps {
  liveEvents: LiveEventMessage[];
}

function formatHazard(hazard: string) {
  return hazard
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function formatTime(iso?: string) {
  if (!iso) return "--:--";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "--:--"
    : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function DashboardPage({ liveEvents }: DashboardPageProps) {
  const { token, role } = useAuth();
  const navigate = useNavigate();
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<IncidentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const loadIncidents = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.listIncidents(token, 50, 0);
      setIncidents(data);
      setSelectedId((prev) => {
        if (prev && data.some((i) => i.id === prev)) return prev;
        return data[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incidents.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  const loadDetail = useCallback(
    async (id: string) => {
      if (!token) return;
      try {
        const res = await api.getIncident(token, id);
        setDetail(res);
      } catch {
        setDetail(null);
      }
    },
    [token],
  );

  useEffect(() => {
    void loadIncidents();
  }, [loadIncidents]);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail]);

  // Refresh when live WebSocket events arrive
  useEffect(() => {
    const latest = liveEvents[0];
    if (!latest) return;
    if (
      latest.type === "incident.updated" ||
      latest.type === "event.created" ||
      latest.type === "plan.updated"
    ) {
      void loadIncidents();
      if (selectedId) void loadDetail(selectedId);
    }
  }, [liveEvents, loadIncidents, loadDetail, selectedId]);

  const telemetryData = useMemo(() => {
    const sensorEvents = liveEvents
      .filter((e) => e.type === "sensor.reading")
      .slice(0, 12)
      .reverse();

    if (sensorEvents.length > 0) {
      return sensorEvents.map((e, idx) => {
        const val = Number(e.data.value ?? 0);
        const type = String(e.data.sensor_type ?? "water_level");
        const time = e.data.recorded_at
          ? formatTime(String(e.data.recorded_at))
          : `T-${sensorEvents.length - idx}`;
        return {
          time,
          waterLevel: type === "water_level" ? val : 2.1,
          gas: type === "gas" ? val : 22,
        };
      });
    }

    // Baseline standby series before live sensor packets arrive
    return [
      { time: "14:00", waterLevel: 1.4, gas: 18 },
      { time: "14:10", waterLevel: 1.9, gas: 21 },
      { time: "14:20", waterLevel: 2.3, gas: 24 },
      { time: "14:30", waterLevel: 2.8, gas: 31 },
      { time: "14:40", waterLevel: 2.5, gas: 27 },
    ];
  }, [liveEvents]);

  async function handlePlanAction(action: "approve" | "reject") {
    if (!token || !detail?.plan) return;
    setActionBusy(true);
    setActionMessage(null);
    try {
      await api.patchPlan(token, detail.plan.id, { action });
      setActionMessage(`Plan ${action === "approve" ? "approved" : "rejected"}.`);
      await loadDetail(detail.incident.id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setActionMessage("Commander role required to approve or reject plans.");
      } else {
        setActionMessage(err instanceof Error ? err.message : "Action failed.");
      }
    } finally {
      setActionBusy(false);
    }
  }

  const selectedIncident =
    detail?.incident ?? incidents.find((i) => i.id === selectedId) ?? null;

  const peoplePct = Math.min(100, Math.round(((selectedIncident?.people_at_risk ?? 0) / 50) * 100) || 40);
  const infraPct = Math.min(100, (selectedIncident?.severity ?? 1) * 18);
  const envPct = Math.min(100, (selectedIncident?.triage_severity ?? 1) * 16);

  if (loading && incidents.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-slate-400">
        Loading command dashboard...
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-panel rounded-2xl border border-[#ff505d]/40 p-6 text-center">
        <p className="text-sm font-semibold text-[#ff505d]">{error}</p>
        <button
          onClick={() => void loadIncidents()}
          className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#1c6fe8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#4da3ff]"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      </div>
    );
  }

  if (incidents.length === 0) {
    return <EmptyIncidents />;
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      {/* Left column: Ranked Incidents + Live Feed */}
      <div className="flex flex-col gap-4 xl:col-span-3">
        <section className="glass-panel flex flex-col rounded-2xl p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-bold text-white">
              Incidents ({incidents.length})
            </h2>
            <button
              onClick={() => void loadIncidents()}
              className="inline-flex items-center gap-1 text-xs font-medium text-[#4da3ff] hover:underline"
            >
              <RefreshCw className="h-3 w-3" /> Refresh
            </button>
          </div>
          <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {incidents.map((inc) => {
              const active = inc.id === selectedId;
              return (
                <button
                  key={inc.id}
                  onClick={() => setSelectedId(inc.id)}
                  className={`flex w-full items-center gap-3 rounded-xl border p-2.5 text-left transition ${
                    active
                      ? "border-[#4da3ff]/70 bg-[#1c6fe8]/15"
                      : "border-slate-800/80 bg-[#0b1526]/70 hover:border-slate-700"
                  }`}
                >
                  <SeverityBadge severity={inc.triage_severity} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-semibold text-white">
                      {formatHazard(inc.hazard_type)}
                    </div>
                    <div className="truncate text-xs text-slate-400">
                      {inc.location_name || "Mumbai"}
                    </div>
                  </div>
                  <span className="shrink-0 text-[11px] text-slate-400">
                    {formatTime(inc.latest_event_at)}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <section className="glass-panel rounded-2xl p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-white">
              <Radio className="h-4 w-4 text-[#1ddc97]" /> Live Feed
            </h3>
            <Link to="/upload" className="text-xs font-medium text-[#4da3ff] hover:underline">
              Ingest →
            </Link>
          </div>
          {/* Stylized audio pulse bar */}
          <div className="mb-3 flex h-12 items-center justify-center gap-1 rounded-xl border border-slate-800 bg-[#060d18] px-3">
            {[16, 28, 42, 22, 56, 34, 48, 66, 30, 52, 24, 40, 20, 32, 18].map((h, i) => (
              <span
                key={i}
                className="w-1 rounded-full bg-gradient-to-t from-[#1c6fe8] to-[#1ddc97]"
                style={{ height: `${Math.max(10, Math.round((h / 100) * 38))}px` }}
              />
            ))}
          </div>
          <div className="space-y-1.5 text-xs">
            {liveEvents.slice(0, 3).map((evt, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between rounded-lg bg-[#0b1526]/80 px-2.5 py-1.5 text-slate-300"
              >
                <span className="truncate font-medium">{evt.type}</span>
                <span className="text-[10px] text-slate-500">live</span>
              </div>
            ))}
            {liveEvents.length === 0 && (
              <p className="text-[11px] text-slate-400">
                Listening for real-time audio, video, and sensor events...
              </p>
            )}
          </div>
        </section>
      </div>

      {/* Center column: Map + Sensor Telemetry */}
      <div className="flex flex-col gap-4 xl:col-span-5">
        <section className="glass-panel flex min-h-[380px] flex-1 flex-col rounded-2xl p-3">
          <IncidentMap
            incidents={incidents}
            selectedId={selectedId}
            onSelect={(id) => setSelectedId(id)}
          />
        </section>

        <section className="glass-panel rounded-2xl p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-bold text-white">Sensor Telemetry</h3>
            <Link to="/sensors" className="text-xs font-medium text-[#4da3ff] hover:underline">
              Open Sensors →
            </Link>
          </div>
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={telemetryData}>
                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                <XAxis dataKey="time" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0b1526",
                    borderColor: "#334155",
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="waterLevel"
                  name="Water Level (m)"
                  stroke="#4da3ff"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="gas"
                  name="Gas (ppm)"
                  stroke="#f5b841"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Right column: Selected Incident Details */}
      <div className="flex flex-col gap-4 xl:col-span-4">
        {selectedIncident && (
          <section className="glass-panel flex flex-1 flex-col rounded-2xl p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-bold text-white">Incident Details</h2>
              <Link
                to={`/incidents/${selectedIncident.id}`}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#4da3ff] hover:underline"
              >
                Full View <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <SeverityBadge severity={selectedIncident.triage_severity} showLabel />
              <VerificationBadge status={selectedIncident.verification} />
            </div>

            <h3 className="text-xl font-extrabold text-white">
              {formatHazard(selectedIncident.hazard_type)}
            </h3>
            <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-400">
              <MapPin className="h-3.5 w-3.5 text-[#4da3ff]" />
              {selectedIncident.location_name || "Mumbai"} ·{" "}
              {formatTime(selectedIncident.latest_event_at)}
            </p>
            {selectedIncident.verification_reason && (
              <p className="mt-2 rounded-lg bg-[#0b1526]/80 px-3 py-2 text-xs text-slate-300">
                {selectedIncident.verification_reason}
              </p>
            )}

            {/* Severity Breakdown */}
            <div className="mt-4 space-y-2.5">
              <h4 className="text-xs font-bold tracking-wider text-slate-300 uppercase">
                Severity Breakdown
              </h4>
              {[
                { label: "People Risk", value: peoplePct, color: "bg-[#ff505d]" },
                { label: "Infra Risk", value: infraPct, color: "bg-[#f5b841]" },
                { label: "Environmental", value: envPct, color: "bg-[#1c6fe8]" },
              ].map((bar) => (
                <div key={bar.label} className="space-y-1">
                  <div className="flex justify-between text-xs text-slate-300">
                    <span>{bar.label}</span>
                    <span className="font-semibold">{bar.value}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full ${bar.color}`}
                      style={{ width: `${bar.value}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>

            {/* Evidence summary */}
            <div className="mt-4">
              <div className="mb-2 flex items-center justify-between">
                <h4 className="text-xs font-bold tracking-wider text-slate-300 uppercase">
                  Evidence ({detail?.events.length ?? 0})
                </h4>
                <Link
                  to={`/incidents/${selectedIncident.id}`}
                  className="text-xs text-[#4da3ff] hover:underline"
                >
                  View All →
                </Link>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {(detail?.events ?? []).slice(0, 3).map((ev) => (
                  <div
                    key={ev.id}
                    className="rounded-lg border border-slate-700/70 bg-[#0b1526] p-2 text-center"
                  >
                    <div className="text-[10px] font-bold tracking-wider text-[#4da3ff] uppercase">
                      {ev.source}
                    </div>
                    <div className="mt-0.5 truncate text-[10px] text-slate-300">
                      {Math.round(ev.confidence * 100)}% conf
                    </div>
                  </div>
                ))}
                {(detail?.events.length ?? 0) === 0 && (
                  <div className="col-span-3 rounded-lg bg-[#0b1526]/60 p-2 text-xs text-slate-400">
                    Loading evidence...
                  </div>
                )}
              </div>
            </div>

            {/* Plan Banner & Actions */}
            <div className="mt-auto pt-4">
              {detail?.plan ? (
                <div className="space-y-3">
                  <ShortageBanner shortages={detail.plan.shortages ?? []} />
                  <div
                    className={`rounded-xl border p-3.5 ${
                      detail.plan.status === "approved"
                        ? "border-[#1ddc97]/50 bg-[#1ddc97]/10"
                        : "border-[#f5b841]/50 bg-[#f5b841]/10"
                    }`}
                  >
                    <div className="flex items-center gap-2 text-xs font-bold tracking-wider uppercase">
                      {detail.plan.status === "approved" ? (
                        <>
                          <CheckCircle2 className="h-4 w-4 text-[#1ddc97]" />
                          <span className="text-[#1ddc97]">Approved Plan</span>
                        </>
                      ) : (
                        <>
                          <AlertTriangle className="h-4 w-4 text-[#ffd166]" />
                          <span className="text-[#ffd166]">AI-Drafted — Not Approved</span>
                        </>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-300">
                      {detail.plan.plan.steps.length} step(s) · {detail.citations.length} citation(s)
                    </p>
                  </div>

                  {detail.plan.status !== "approved" && detail.plan.status !== "rejected" && (
                    <div className="grid grid-cols-3 gap-2">
                      <button
                        disabled={actionBusy || role !== "commander" || detail.plan.status === "no_protocol_found"}
                        onClick={() => void handlePlanAction("approve")}
                        className="rounded-lg bg-[#1c6fe8] py-2 text-xs font-bold text-white transition hover:bg-[#4da3ff] disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => navigate(`/incidents/${selectedIncident.id}`)}
                        className="rounded-lg border border-slate-700 bg-slate-900 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
                      >
                        Edit
                      </button>
                      <button
                        disabled={actionBusy || role !== "commander"}
                        onClick={() => void handlePlanAction("reject")}
                        className="rounded-lg border border-slate-700 bg-slate-900 py-2 text-xs font-semibold text-slate-200 hover:border-[#ff505d]/60 hover:text-[#ff505d] disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <button
                  onClick={() => navigate(`/incidents/${selectedIncident.id}`)}
                  className="w-full rounded-lg bg-[#f5b841] py-2.5 text-sm font-bold text-slate-950 transition hover:bg-[#ffd166]"
                >
                  Open Incident & Generate Plan
                </button>
              )}
              {actionMessage && (
                <p className="mt-2 text-xs text-[#ffd166]">{actionMessage}</p>
              )}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
