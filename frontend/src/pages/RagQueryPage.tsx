import { useState, type FormEvent } from "react";
import { BookOpen, Search } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { NoProtocolNotice } from "../components/Badges";
import type { RagResult } from "../types/api";

export function RagQueryPage() {
  const { token } = useAuth();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<RagResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!token || !query.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.queryRag(token, query.trim(), 6);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex items-center gap-2">
        <BookOpen className="h-6 w-6 text-[#4da3ff]" />
        <h1 className="text-2xl font-extrabold text-white">Protocol RAG Search</h1>
      </div>

      <form onSubmit={handleSearch} className="glass-panel flex gap-3 rounded-2xl p-4">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask about NDMA / SDRF emergency protocols..."
          className="flex-1 rounded-xl border border-slate-700 bg-[#060d18] px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#4da3ff] focus:outline-none"
          required
        />
        <button
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-xl bg-[#f5b841] px-5 py-2.5 text-sm font-bold text-slate-950 hover:bg-[#ffd166] disabled:opacity-50"
        >
          <Search className="h-4 w-4" /> {busy ? "Searching..." : "Search"}
        </button>
      </form>

      {error && (
        <div className="rounded-xl border border-[#ff505d]/40 bg-[#ff505d]/10 p-4 text-xs text-[#ff505d]">
          {error}
        </div>
      )}

      {result && result.status === "no_protocol_found" && <NoProtocolNotice />}

      {result && result.status === "answered" && (
        <div className="space-y-4">
          <div className="glass-panel rounded-2xl p-5">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-bold uppercase text-[#1ddc97]">Grounded Answer</span>
              <span className="text-xs text-slate-400">
                Best similarity: {(result.best_similarity * 100).toFixed(1)}%
              </span>
            </div>
            <p className="whitespace-pre-line text-sm leading-relaxed text-slate-200">
              {result.answer}
            </p>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {result.citations.map((c, idx) => (
              <div key={c.chunk_id} className="glass-panel rounded-xl p-4">
                <div className="text-xs font-bold text-white">
                  [{idx + 1}] {c.doc_name} (Pg. {c.page})
                </div>
                <p className="mt-1 text-xs text-slate-400">{c.snippet}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
