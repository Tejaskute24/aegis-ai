import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Download } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api, ApiError } from "../lib/api";
import type { AuditRow } from "../types/api";

const PAGE_SIZE = 20;

export function AuditLogPage() {
  const { token } = useAuth();
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [page, setPage] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.listAudit(token, PAGE_SIZE, page * PAGE_SIZE);
      setRows(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setError("Commander role is required to view the audit log.");
      } else {
        setError(err instanceof Error ? err.message : "Failed to load audit log.");
      }
    } finally {
      setLoading(false);
    }
  }, [token, page]);

  useEffect(() => {
    void load();
  }, [load]);

  function exportCsv() {
    const header = ["Time", "Actor", "Action", "Entity Type", "Entity ID"];
    const lines = rows.map((r) => [
      r.created_at,
      r.actor ?? "system",
      r.action,
      r.entity_type,
      r.entity_id ?? "",
    ]);
    const csv = [header, ...lines].map((l) => l.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "aegis-audit-log.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-white">Audit Log</h1>
        <button
          disabled={rows.length === 0}
          onClick={exportCsv}
          className="inline-flex items-center gap-2 rounded-lg bg-[#1c6fe8] px-4 py-2 text-xs font-bold text-white hover:bg-[#4da3ff] disabled:opacity-50"
        >
          <Download className="h-3.5 w-3.5" /> Export CSV
        </button>
      </div>

      {error ? (
        <div className="glass-panel rounded-2xl border border-[#f5b841]/40 p-6 text-center text-sm text-[#ffd166]">
          {error}
        </div>
      ) : (
        <div className="glass-panel overflow-hidden rounded-2xl">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-800 bg-[#060d18] text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Time</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {loading && (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-xs text-slate-400">
                      Loading audit log...
                    </td>
                  </tr>
                )}
                {!loading && rows.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-xs text-slate-400">
                      No audit entries yet.
                    </td>
                  </tr>
                )}
                {rows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-200">
                      {r.actor ? `${r.actor.slice(0, 8)}...` : "System"}
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-white">{r.action}</td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {r.entity_type} {r.entity_id ? `(${r.entity_id.slice(0, 8)}...)` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-end gap-2 border-t border-slate-800 px-4 py-3">
            <button
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="rounded-lg border border-slate-700 p-1.5 text-slate-300 disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="px-2 text-xs font-semibold text-white">Page {page + 1}</span>
            <button
              disabled={rows.length < PAGE_SIZE}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-700 p-1.5 text-slate-300 disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
