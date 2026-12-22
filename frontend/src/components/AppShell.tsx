import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  BookOpen,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Palette,
  Upload,
  UserCheck,
  X,
} from "lucide-react";
import { AegisLogo } from "./AegisLogo";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/sensors", label: "Sensors", icon: Activity },
  { to: "/upload", label: "Upload Evidence", icon: Upload },
  { to: "/resources", label: "Resources", icon: Package },
  { to: "/audit", label: "Audit Log", icon: ClipboardList },
  { to: "/access-requests", label: "Access Requests", icon: UserCheck },
  { to: "/rag", label: "Protocol RAG", icon: BookOpen },
  { to: "/style-guide", label: "Style Guide", icon: Palette },
];

export function AppShell({
  wsConnected,
  children,
}: {
  wsConnected: boolean;
  children: ReactNode;
}) {
  const { email, role, signOut } = useAuth();
  const navigate = useNavigate();
  const [clock, setClock] = useState(() => new Date());
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    const id = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  async function handleLogout() {
    await signOut();
    navigate("/login");
  }

  const initials = (email || "AE").slice(0, 2).toUpperCase();

  return (
    <div className="flex min-h-screen bg-[#08111e] text-slate-100">
      {/* Mobile overlay */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-60 flex-col border-r border-slate-800/80 bg-[#060d18] transition-transform lg:static lg:translate-x-0 ${
          drawerOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
          <NavLink to="/dashboard" onClick={() => setDrawerOpen(false)}>
            <AegisLogo size={30} />
          </NavLink>
          <button
            className="text-slate-400 hover:text-white lg:hidden"
            onClick={() => setDrawerOpen(false)}
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setDrawerOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-[#1c6fe8] text-white shadow-[0_0_18px_rgba(28,111,232,0.35)]"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-800/80 p-4">
          <div className="mb-3 flex items-center gap-2 text-xs">
            <span
              className={`h-2 w-2 rounded-full ${wsConnected ? "bg-[#1ddc97]" : "bg-[#ffd166]"}`}
            />
            <span className={wsConnected ? "text-[#1ddc97]" : "text-[#ffd166]"}>
              {wsConnected ? "System Online" : "Polling / Reconnecting"}
            </span>
          </div>
          <p className="mb-3 text-[11px] text-slate-400">Mumbai Region</p>
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700/80 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-[#ff505d]/50 hover:text-[#ff505d]"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-800/80 bg-[#08111e]/90 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg border border-slate-700 p-1.5 text-slate-300 lg:hidden"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                wsConnected
                  ? "bg-[#1ddc97]/15 text-[#1ddc97] border border-[#1ddc97]/30"
                  : "bg-[#ffd166]/15 text-[#ffd166] border border-[#ffd166]/30"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${wsConnected ? "bg-[#1ddc97] animate-pulse" : "bg-[#ffd166]"}`}
              />
              {wsConnected ? "Live" : "Connecting"}
            </span>
            <span className="hidden text-xs text-slate-400 sm:inline">
              {clock.toLocaleDateString(undefined, {
                weekday: "short",
                month: "short",
                day: "numeric",
                year: "numeric",
              })}{" "}
              · {clock.toLocaleTimeString()}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <span className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-semibold capitalize text-slate-200">
              {role}
            </span>
            <div
              title={email || "User"}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1c6fe8] text-xs font-bold text-white"
            >
              {initials}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
