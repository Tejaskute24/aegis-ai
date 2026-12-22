import { useCallback, useEffect, useState } from "react";
import { Minus, Package, Plus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api, ApiError } from "../lib/api";
import type { ResourceItem } from "../types/api";

export function ResourcesPage() {
  const { token, role } = useAuth();
  const [items, setItems] = useState<ResourceItem[]>([]);
  const [draft, setDraft] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    try {
      const res = await api.listResources(token);
      setItems(res);
      setDraft(Object.fromEntries(res.map((r) => [r.id, r.quantity])));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load resources.");
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  function adjust(id: string, delta: number) {
    setDraft((prev) => ({
      ...prev,
      [id]: Math.max(0, (prev[id] ?? 0) + delta),
    }));
  }

  async function saveAll() {
    if (!token) return;
    setBusy(true);
    setNotice(null);
    try {
      for (const item of items) {
        const nextQty = draft[item.id];
        if (nextQty !== undefined && nextQty !== item.quantity) {
          await api.updateResource(token, item.id, nextQty, item.location_name ?? undefined);
        }
      }
      setNotice("Inventory updated.");
      await load();
    } catch (err) {
      setNotice(
        err instanceof ApiError && err.status === 403
          ? "Commander role required to update inventory."
          : err instanceof Error
            ? err.message
            : "Failed to update inventory.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <h1 className="text-2xl font-extrabold text-white">Resources & Inventory</h1>
      {notice && (
        <div className="rounded-xl border border-[#4da3ff]/40 bg-[#1c6fe8]/10 px-4 py-2.5 text-xs text-slate-200">
          {notice}
        </div>
      )}
      <div className="glass-panel divide-y divide-slate-800/80 rounded-2xl p-4">
        {items.map((item) => (
          <div key={item.id} className="flex items-center justify-between gap-4 py-3.5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#1c6fe8]/15 text-[#4da3ff]">
                <Package className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-bold text-white">{item.name}</div>
                <div className="text-xs text-slate-400">
                  {item.type} · {item.location_name || "Central Depot"}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="w-14 text-right text-lg font-extrabold text-white">
                {draft[item.id] ?? item.quantity}
              </span>
              <button
                onClick={() => adjust(item.id, -1)}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
                aria-label="Decrease"
              >
                <Minus className="h-4 w-4" />
              </button>
              <button
                onClick={() => adjust(item.id, 1)}
                className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800"
                aria-label="Increase"
              >
                <Plus className="h-4 w-4" />
              </button>
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <p className="py-8 text-center text-sm text-slate-400">No resources found.</p>
        )}
      </div>

      <div className="flex justify-end">
        <button
          disabled={busy || role !== "commander"}
          onClick={() => void saveAll()}
          className="rounded-lg bg-[#f5b841] px-6 py-2.5 text-sm font-bold text-slate-950 hover:bg-[#ffd166] disabled:opacity-50"
        >
          {busy ? "Saving..." : "Update Inventory"}
        </button>
      </div>
    </div>
  );
}
