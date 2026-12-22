const SWATCHES = [
  { name: "Primary", hex: "#4da3ff", cls: "bg-[#4da3ff]" },
  { name: "Success", hex: "#1ddc97", cls: "bg-[#1ddc97]" },
  { name: "Warning", hex: "#ffd166", cls: "bg-[#ffd166]" },
  { name: "Danger", hex: "#ff505d", cls: "bg-[#ff505d]" },
];

export function StyleGuidePage() {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white">Style Guide</h1>
        <p className="text-sm text-slate-400">Design system for a safer tomorrow.</p>
      </div>

      <div className="glass-panel rounded-2xl p-6">
        <h2 className="mb-4 text-base font-bold text-white">Colour Palette</h2>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {SWATCHES.map((s) => (
            <div key={s.name} className="space-y-2">
              <div className={`h-16 w-full rounded-xl ${s.cls}`} />
              <div className="text-sm font-semibold text-white">{s.name}</div>
              <div className="font-mono text-xs text-slate-400">{s.hex}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="glass-panel rounded-2xl p-6">
        <h2 className="mb-4 text-base font-bold text-white">UI Components</h2>
        <div className="flex flex-wrap gap-3">
          <button className="rounded-xl bg-[#1c6fe8] px-5 py-2.5 text-sm font-bold text-white">
            Primary
          </button>
          <button className="rounded-xl bg-gradient-to-r from-[#f5b841] to-[#ffd166] px-5 py-2.5 text-sm font-bold text-slate-950">
            Action Gold
          </button>
          <button className="rounded-xl bg-slate-800 px-5 py-2.5 text-sm font-semibold text-slate-100">
            Secondary
          </button>
          <button className="rounded-xl border border-slate-600 px-5 py-2.5 text-sm font-semibold text-slate-200">
            Outline
          </button>
        </div>
      </div>
    </div>
  );
}
