import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Clock, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { supabase } from "../lib/supabase";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types/api";

interface AccessRequestRow {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  requested_role: UserRole;
  status: "pending" | "approved" | "rejected";
  created_at: string;
  reviewed_at: string | null;
}

export function AccessRequestsPage() {
  const { role } = useAuth();
  const [rows, setRows] = useState<AccessRequestRow[]>([]);
  const [grantRoles, setGrantRoles] = useState<Record<string, UserRole>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!supabase) {
      setError("Supabase is not configured.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const { data, error: qErr } = await supabase
      .from("access_requests")
      .select("id, user_id, email, full_name, requested_role, status, created_at, reviewed_at")
      .order("created_at", { ascending: false });

    if (qErr) {
      setError(qErr.message);
    } else {
      const list = (data ?? []) as AccessRequestRow[];
      setRows(list);
      setGrantRoles(
        Object.fromEntries(list.map((r) => [r.id, r.requested_role])),
      );
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleApprove(row: AccessRequestRow) {
    if (!supabase) return;
    setBusyId(row.id);
    setNotice(null);
    setError(null);
    const chosenRole = grantRoles[row.id] ?? row.requested_role;
    const { error: rpcErr } = await supabase.rpc("approve_access_request", {
      p_request_id: row.id,
      p_grant_role: chosenRole,
    });
    if (rpcErr) {
      setError(rpcErr.message);
    } else {
      setNotice(`Approved ${row.email} as ${chosenRole}.`);
      await load();
    }
    setBusyId(null);
  }

  async function handleReject(row: AccessRequestRow) {
    if (!supabase) return;
    setBusyId(row.id);
    setNotice(null);
    setError(null);
    const { error: rpcErr } = await supabase.rpc("reject_access_request", {
      p_request_id: row.id,
    });
    if (rpcErr) {
      setError(rpcErr.message);
    } else {
      setNotice(`Rejected ${row.email}.`);
      await load();
    }
    setBusyId(null);
  }

  if (role !== "commander") {
    return (
      <div className="glass-panel mx-auto max-w-2xl rounded-2xl border border-[#f5b841]/40 p-6 text-center text-sm text-[#ffd166]">
        Commander role is required to review and approve user access requests.
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-[#f5b841]" />
          <h1 className="text-2xl font-extrabold text-white">Access Requests</h1>
        </div>
        <button
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {notice && (
        <div className="rounded-xl border border-[#1ddc97]/40 bg-[#1ddc97]/10 px-4 py-2.5 text-xs text-[#1ddc97]">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-[#ff505d]/40 bg-[#ff505d]/10 px-4 py-2.5 text-xs text-[#ff8b94]">
          {error}
        </div>
      )}

      <div className="glass-panel overflow-hidden rounded-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-[#060d18] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Person</th>
                <th className="px-4 py-3">Requested</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Role to Grant</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-xs text-slate-400">
                    Loading requests...
                  </td>
                </tr>
              )}
              {!loading && rows.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-xs text-slate-400">
                    No access requests yet.
                  </td>
                </tr>
              )}
              {rows.map((r) => (
                <tr key={r.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3">
                    <div className="text-sm font-semibold text-white">
                      {r.full_name || "Unnamed User"}
                    </div>
                    <div className="text-xs text-slate-400">{r.email}</div>
                  </td>
                  <td className="px-4 py-3 text-xs capitalize text-slate-300">
                    {r.requested_role}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {r.status === "pending" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#ffd166]/15 px-2.5 py-0.5 font-semibold text-[#ffd166]">
                        <Clock className="h-3 w-3" /> Pending
                      </span>
                    )}
                    {r.status === "approved" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#1ddc97]/15 px-2.5 py-0.5 font-semibold text-[#1ddc97]">
                        <CheckCircle2 className="h-3 w-3" /> Approved
                      </span>
                    )}
                    {r.status === "rejected" && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#ff505d]/15 px-2.5 py-0.5 font-semibold text-[#ff505d]">
                        <XCircle className="h-3 w-3" /> Rejected
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {r.status === "pending" ? (
                      <select
                        value={grantRoles[r.id] ?? r.requested_role}
                        onChange={(e) =>
                          setGrantRoles((prev) => ({
                            ...prev,
                            [r.id]: e.target.value as UserRole,
                          }))
                        }
                        className="rounded-lg border border-slate-700 bg-[#060d18] px-2.5 py-1 text-xs text-white"
                      >
                        <option value="viewer">Viewer</option>
                        <option value="commander">Commander</option>
                      </select>
                    ) : (
                      <span className="text-xs text-slate-500">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {r.status === "pending" ? (
                      <div className="inline-flex gap-2">
                        <button
                          disabled={busyId === r.id}
                          onClick={() => void handleApprove(r)}
                          className="rounded-lg bg-[#1ddc97] px-3 py-1 text-xs font-bold text-slate-950 hover:brightness-105 disabled:opacity-50"
                        >
                          Approve
                        </button>
                        <button
                          disabled={busyId === r.id}
                          onClick={() => void handleReject(r)}
                          className="rounded-lg border border-[#ff505d]/50 px-3 py-1 text-xs font-semibold text-[#ff505d] hover:bg-[#ff505d]/10 disabled:opacity-50"
                        >
                          Reject
                        </button>
                      </div>
                    ) : (
                      <span className="text-[11px] text-slate-500">
                        {r.reviewed_at ? new Date(r.reviewed_at).toLocaleDateString() : "Done"}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
