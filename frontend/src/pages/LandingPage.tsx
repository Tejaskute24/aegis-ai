import { Link } from "react-router-dom";
import { ArrowRight, Cpu, MapPinned, ShieldCheck, Users } from "lucide-react";
import { AegisLogo } from "../components/AegisLogo";

const FEATURES = [
  {
    icon: Cpu,
    title: "Multi-Source Intelligence",
    desc: "Fuses emergency audio calls, aerial video clips, and live IoT sensor streams into verified incidents.",
  },
  {
    icon: MapPinned,
    title: "AI-Powered Planning",
    desc: "Citation-grounded NDMA/SDMA action plans checked strictly against live available inventory.",
  },
  {
    icon: ShieldCheck,
    title: "Rapid Response",
    desc: "Deterministic severity scoring (S1–S5) and real-time WebSocket triage without LLM guesswork.",
  },
  {
    icon: Users,
    title: "Transparent & Auditable",
    desc: "Human-in-the-loop commander approval with an immutable append-only audit trail.",
  },
];

export function LandingPage() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-[#060d18] text-slate-100">
      {/* Subtle atmospheric glow */}
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(245,184,65,0.16),transparent_45%),radial-gradient(ellipse_at_bottom_left,rgba(28,111,232,0.18),transparent_50%)]" />

      <div className="relative mx-auto flex min-h-screen max-w-7xl flex-col px-4 py-6 sm:px-6 lg:px-8">
        {/* Glass pill navbar */}
        <header className="glass-panel flex items-center justify-between rounded-full px-5 py-3">
          <AegisLogo size={32} />
          <nav className="hidden items-center gap-7 text-sm font-medium text-slate-300 md:flex">
            <a href="#home" className="border-b-2 border-[#f5b841] pb-0.5 text-[#ffd166]">
              Home
            </a>
            <a href="#features" className="hover:text-white">
              Features
            </a>
            <Link to="/style-guide" className="hover:text-white">
              Style Guide
            </Link>
            <Link to="/login" className="hover:text-white">
              Sign In
            </Link>
          </nav>
          <Link
            to="/login"
            className="inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-[#f5b841] to-[#ffd166] px-5 py-2 text-sm font-bold text-slate-950 shadow-[0_0_24px_rgba(245,184,65,0.35)] transition hover:brightness-105"
          >
            Get Started <ArrowRight className="h-4 w-4" />
          </Link>
        </header>

        {/* Hero */}
        <section id="home" className="flex flex-1 flex-col justify-center py-16 lg:py-24">
          <div className="max-w-3xl">
            <h1 className="text-5xl font-extrabold tracking-tight text-white sm:text-6xl lg:text-7xl">
              Aegis-AI
            </h1>
            <h2 className="mt-4 text-3xl font-bold leading-tight text-white sm:text-4xl lg:text-5xl">
              Empowering Emergency
              <br />
              Response with <span className="text-[#f5b841]">Intelligence</span>
            </h2>
            <p className="mt-5 max-w-xl text-base text-slate-300 sm:text-lg">
              Real-time insights. Citation-grounded plans. Human-approved dispatch. Safer
              communities.
            </p>
            <div className="mt-8 flex flex-wrap gap-4">
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#f5b841] to-[#ffd166] px-6 py-3 text-sm font-bold text-slate-950 shadow-[0_0_28px_rgba(245,184,65,0.3)] transition hover:brightness-105"
              >
                Open Command Dashboard <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#features"
                className="glass-panel inline-flex items-center gap-2 rounded-xl px-6 py-3 text-sm font-semibold text-white hover:border-slate-500"
              >
                Explore Features
              </a>
            </div>
          </div>

          {/* 4 glass feature cards */}
          <div id="features" className="mt-16 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="glass-card-gold group flex flex-col justify-between rounded-2xl p-6 transition hover:-translate-y-1"
              >
                <div>
                  <div className="mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-[#f5b841]/15 text-[#f5b841]">
                    <Icon className="h-6 w-6" />
                  </div>
                  <h3 className="text-base font-bold text-white">{title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">{desc}</p>
                </div>
                <div className="mt-4 flex justify-end text-[#f5b841]">
                  <ArrowRight className="h-4 w-4 transition group-hover:translate-x-1" />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
