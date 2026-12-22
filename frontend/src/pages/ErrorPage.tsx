import { Link } from "react-router-dom";
import { AlertTriangle } from "lucide-react";

export function ErrorPage({ message }: { message?: string }) {
  return (
    <div className="relative flex min-h-screen items-center justify-center bg-[#060d18] p-6 text-center">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(245,184,65,0.12),transparent_55%)]" />
      <div className="relative max-w-md">
        <AlertTriangle className="mx-auto mb-4 h-16 w-16 text-[#f5b841]" />
        <h1 className="text-3xl font-extrabold text-white">Something went wrong!</h1>
        <p className="mt-2 text-sm text-slate-400">
          {message || "We couldn't load the requested page."}
        </p>
        <Link
          to="/"
          className="mt-6 inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-[#f5b841] to-[#ffd166] px-6 py-2.5 text-sm font-bold text-slate-950 hover:brightness-105"
        >
          Go Back Home
        </Link>
      </div>
    </div>
  );
}
