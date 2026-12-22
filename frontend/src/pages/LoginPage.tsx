import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  ShieldCheck,
  User,
  UserPlus,
} from "lucide-react";
import { AegisLogo } from "../components/AegisLogo";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types/api";

export function LoginPage() {
  const { signInWithPassword, requestAccess } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"signin" | "request">("signin");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [requestedRole, setRequestedRole] = useState<UserRole>("viewer");
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSubmitting(true);
    try {
      if (mode === "signin") {
        await signInWithPassword(email, password);
        navigate("/dashboard");
      } else {
        await requestAccess(fullName, email, password, requestedRole);
        setSuccess(
          "Access request submitted! A Commander (Admin) must approve your account before you can sign in.",
        );
        setFullName("");
        setPassword("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-[#060d18] p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_left,rgba(245,184,65,0.14),transparent_45%),radial-gradient(ellipse_at_bottom_right,rgba(28,111,232,0.18),transparent_50%)]" />

      <div className="relative grid w-full max-w-5xl overflow-hidden rounded-3xl border border-slate-800 bg-[#08111e]/90 shadow-2xl lg:grid-cols-2">
        {/* Left brand panel */}
        <div className="relative flex flex-col justify-center p-10 lg:p-14">
          <div className="mb-8 inline-block w-fit">
            <AegisLogo size={42} />
          </div>
          <h1 className="text-4xl font-extrabold text-white">Smarter Response.</h1>
          <h2 className="mt-1 text-3xl font-bold text-[#f5b841]">Safer Communities.</h2>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-slate-300">
            Access the real-time Aegis-AI Emergency Command Dashboard powered by deterministic
            scoring, live IoT telemetry, and citation-grounded response planning.
          </p>
        </div>

        {/* Right sign-in / request-access card */}
        <div className="flex flex-col justify-center border-t border-slate-800 bg-[#0b1526]/90 p-8 lg:border-l lg:border-t-0 lg:p-12">
          <h3 className="text-2xl font-bold text-white">
            {mode === "signin" ? "Welcome Back" : "Request Access"}
          </h3>
          <p className="mt-1 text-sm text-slate-400">
            {mode === "signin"
              ? "Sign in to access the Emergency Command Dashboard"
              : "Submit your details for Admin / Commander approval"}
          </p>

          <div className="mt-5 flex rounded-lg border border-slate-700/70 bg-[#060d18] p-1 text-xs font-semibold">
            <button
              type="button"
              onClick={() => {
                setMode("signin");
                setError(null);
                setSuccess(null);
              }}
              className={`flex-1 rounded-md py-1.5 transition ${
                mode === "signin" ? "bg-[#1c6fe8] text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("request");
                setError(null);
                setSuccess(null);
              }}
              className={`flex-1 rounded-md py-1.5 transition ${
                mode === "request" ? "bg-[#1c6fe8] text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              Request Access
            </button>
          </div>

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {mode === "request" && (
              <div className="relative">
                <User className="absolute top-3.5 left-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  required
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-[#060d18] py-3 pr-4 pl-10 text-sm text-white placeholder-slate-500 focus:border-[#f5b841] focus:outline-none"
                />
              </div>
            )}

            <div className="relative">
              <Mail className="absolute top-3.5 left-3.5 h-4 w-4 text-slate-400" />
              <input
                type="email"
                required
                placeholder="Email Address"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-[#060d18] py-3 pr-4 pl-10 text-sm text-white placeholder-slate-500 focus:border-[#f5b841] focus:outline-none"
              />
            </div>

            <div className="relative">
              <Lock className="absolute top-3.5 left-3.5 h-4 w-4 text-slate-400" />
              <input
                type={showPw ? "text" : "password"}
                required
                minLength={mode === "request" ? 6 : undefined}
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-[#060d18] py-3 pr-10 pl-10 text-sm text-white placeholder-slate-500 focus:border-[#f5b841] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute top-3.5 right-3.5 text-slate-400 hover:text-white"
                aria-label="Toggle password visibility"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>

            {mode === "request" && (
              <div className="space-y-1">
                <label className="text-xs font-medium text-slate-400">Requested Role</label>
                <select
                  value={requestedRole}
                  onChange={(e) => setRequestedRole(e.target.value as UserRole)}
                  className="w-full rounded-xl border border-slate-700 bg-[#060d18] px-3.5 py-2.5 text-sm text-white focus:border-[#f5b841] focus:outline-none"
                >
                  <option value="viewer">Viewer (Read-only)</option>
                  <option value="commander">Commander (Approve &amp; Manage)</option>
                </select>
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-[#ff505d]/40 bg-[#ff505d]/10 px-3 py-2 text-xs text-[#ff8b94]">
                {error}
              </div>
            )}

            {success && (
              <div className="flex items-start gap-2 rounded-lg border border-[#1ddc97]/40 bg-[#1ddc97]/10 px-3 py-2.5 text-xs text-[#1ddc97]">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{success}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#f5b841] to-[#ffd166] py-3 text-sm font-bold text-slate-950 transition hover:brightness-105 disabled:opacity-60"
            >
              {mode === "signin" ? (
                <>
                  {submitting ? "Signing In..." : "Sign In"} <ArrowRight className="h-4 w-4" />
                </>
              ) : (
                <>
                  <UserPlus className="h-4 w-4" />
                  {submitting ? "Submitting Request..." : "Submit Request for Approval"}
                </>
              )}
            </button>
          </form>

          <div className="mt-6 flex items-center justify-center gap-2 text-xs text-slate-400">
            <ShieldCheck className="h-4 w-4 text-[#1ddc97]" />
            Secure &amp; Encrypted Access
          </div>
        </div>
      </div>
    </div>
  );
}
