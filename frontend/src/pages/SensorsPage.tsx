import { useMemo, useState, type FormEvent } from "react";
import { AlertTriangle, Droplets, Flame, Radio } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import type { SensorType } from "../types/api";

const THRESHOLDS: Record<SensorType, { label: string; unit: string; critical: number }> = {
  water_level: { label: "Water Level", unit: "m", critical: 3.0 },
  gas: { label: "Gas", unit: "ppm", critical: 50 },
  vibration: { label: "Vibration", unit: "mm/s", critical: 7.0 },
};

const INITIAL_SERIES: Record<SensorType, Array<{ time: string; value: number }>> = {
  water_level: [
    { time: "14:00", value: 1.5 },
    { time: "14:10", value: 2.1 },
    { time: "14:20", value: 3.2 },
    { time: "14:30", value: 2.6 },
  ],
  gas: [
    { time: "14:00", value: 18 },
    { time: "14:10", value: 25 },
    { time: "14:20", value: 39 },
    { time: "14:30", value: 32 },
  ],
  vibration: [
    { time: "14:00", value: 2.0 },
    { time: "14:10", value: 3.4 },
    { time: "14:20", value: 4.8 },
    { time: "14:30", value: 3.9 },
  ],
};

export function SensorsPage() {
  const { token, role } = useAuth();
  const [activeType, setActiveType] = useState<SensorType>("water_level");
  const [series, setSeries] = useState(INITIAL_SERIES);
  const [alerts, setAlerts] = useState<Array<{ title: string; time: string; severity: string }>>([
    { title: "Water Level Critical", time: "14:20", severity: "critical" },
    { title: "Gas Reading Elevated", time: "14:20", severity: "warn" },
  ]);

  const [sensorId, setSensorId] = useState("mumbai-sensor-01");
  const [value, setValue] = useState("3.8");
  const [lat, setLat] = useState("19.0728");
  const [lng, setLng] = useState("72.8826");
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const meta = THRESHOLDS[activeType];
  const currentSeries = series[activeType];
  const latestVal = currentSeries[currentSeries.length - 1]?.value ?? 0;
  const isCritical = useMemo(() => latestVal >= meta.critical, [latestVal, meta.critical]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setBusy(true);
    setStatusMsg(null);
    const numVal = Number(value);
    try {
      const res = await api.ingestSensor(token, {
        sensor_id: sensorId.trim(),
        sensor_type: activeType,
        value: numVal,
        unit: meta.unit,
        lat: Number(lat),
        lng: Number(lng),
      });
      const nowLabel = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      setSeries((prev) => ({
        ...prev,
        [activeType]: [...prev[activeType].slice(-9), { time: nowLabel, value: numVal }],
      }));
      if (res.alert || numVal >= meta.critical) {
        setAlerts((prev) => [
          { title: `${meta.label} Critical (${numVal} ${meta.unit})`, time: nowLabel, severity: "critical" },
          ...prev.slice(0, 6),
        ]);
      }
      setStatusMsg(
        res.alert
          ? "Alert triggered and forwarded to incident fusion engine."
          : "Sensor reading recorded.",
      );
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to push sensor reading.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-extrabold text-white">Sensors Dashboard</h1>
        <div className="flex gap-2 rounded-xl border border-slate-800 bg-[#060d18] p-1">
          {(["water_level", "gas", "vibration"] as SensorType[]).map((t) => (
            <button
              key={t}
              onClick={() => setActiveType(t)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                activeType === t
                  ? "bg-[#1c6fe8] text-white"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              {t === "water_level" ? (
                <Droplets className="h-3.5 w-3.5" />
              ) : t === "gas" ? (
                <Flame className="h-3.5 w-3.5" />
              ) : (
                <Radio className="h-3.5 w-3.5" />
              )}
              {THRESHOLDS[t].label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="glass-panel rounded-2xl p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-bold text-white">
              {meta.label} — Mumbai ({meta.unit})
            </h2>
            <span className="text-xs font-semibold text-[#ff505d]">
              Critical Threshold: {meta.critical} {meta.unit}
            </span>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={currentSeries}>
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
                <ReferenceLine
                  y={meta.critical}
                  stroke="#ff505d"
                  strokeDasharray="6 4"
                  label={{ value: "Critical", fill: "#ff505d", fontSize: 11 }}
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  stroke="#4da3ff"
                  strokeWidth={2.5}
                  dot={{ r: 4 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {isCritical && (
            <div className="mt-4 flex items-center gap-3 rounded-xl border border-[#f5b841]/50 bg-[#f5b841]/10 p-3.5">
              <AlertTriangle className="h-5 w-5 shrink-0 text-[#f5b841]" />
              <div className="text-xs text-slate-200">
                <strong className="text-[#ffd166]">Alert:</strong> {meta.label} crossed critical
                threshold ({latestVal} {meta.unit}).
              </div>
            </div>
          )}
        </div>

        <div className="space-y-4">
          <div className="glass-panel rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Recent Alerts</h3>
            <div className="space-y-2">
              {alerts.map((a, i) => (
                <div
                  key={i}
                  className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0b1526] px-3 py-2.5 text-xs"
                >
                  <span
                    className={a.severity === "critical" ? "text-[#ff505d] font-semibold" : "text-[#ffd166] font-semibold"}
                  >
                    {a.title}
                  </span>
                  <span className="text-slate-500">{a.time}</span>
                </div>
              ))}
            </div>
          </div>

          <form onSubmit={handleSubmit} className="glass-panel space-y-3 rounded-2xl p-5">
            <h3 className="text-sm font-bold text-white">Push Sensor Reading</h3>
            <input
              value={sensorId}
              onChange={(e) => setSensorId(e.target.value)}
              placeholder="Sensor ID"
              className="w-full rounded-lg border border-slate-700 bg-[#060d18] px-3 py-2 text-xs text-white"
              required
            />
            <div className="grid grid-cols-3 gap-2">
              <input
                type="number"
                step="0.1"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder="Value"
                className="rounded-lg border border-slate-700 bg-[#060d18] px-2.5 py-2 text-xs text-white"
                required
              />
              <input
                type="number"
                step="0.0001"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                placeholder="Lat"
                className="rounded-lg border border-slate-700 bg-[#060d18] px-2.5 py-2 text-xs text-white"
                required
              />
              <input
                type="number"
                step="0.0001"
                value={lng}
                onChange={(e) => setLng(e.target.value)}
                placeholder="Lng"
                className="rounded-lg border border-slate-700 bg-[#060d18] px-2.5 py-2 text-xs text-white"
                required
              />
            </div>
            <button
              type="submit"
              disabled={busy || role !== "commander"}
              className="w-full rounded-lg bg-[#f5b841] py-2 text-xs font-bold text-slate-950 hover:bg-[#ffd166] disabled:opacity-50"
            >
              {busy ? "Sending..." : `Send ${meta.label} Reading`}
            </button>
            {statusMsg && <p className="text-[11px] text-slate-300">{statusMsg}</p>}
          </form>
        </div>
      </div>
    </div>
  );
}
