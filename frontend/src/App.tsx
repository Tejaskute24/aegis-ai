import { lazy, Suspense, useCallback, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { useLiveSocket, type LiveEventMessage } from "./hooks/useLiveSocket";
import { AppShell } from "./components/AppShell";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";

const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const IncidentDetailPage = lazy(() =>
  import("./pages/IncidentDetailPage").then((m) => ({ default: m.IncidentDetailPage })),
);
const SensorsPage = lazy(() =>
  import("./pages/SensorsPage").then((m) => ({ default: m.SensorsPage })),
);
const UploadPage = lazy(() =>
  import("./pages/UploadPage").then((m) => ({ default: m.UploadPage })),
);
const ResourcesPage = lazy(() =>
  import("./pages/ResourcesPage").then((m) => ({ default: m.ResourcesPage })),
);
const AuditLogPage = lazy(() =>
  import("./pages/AuditLogPage").then((m) => ({ default: m.AuditLogPage })),
);
const AccessRequestsPage = lazy(() =>
  import("./pages/AccessRequestsPage").then((m) => ({ default: m.AccessRequestsPage })),
);
const RagQueryPage = lazy(() =>
  import("./pages/RagQueryPage").then((m) => ({ default: m.RagQueryPage })),
);
const StyleGuidePage = lazy(() =>
  import("./pages/StyleGuidePage").then((m) => ({ default: m.StyleGuidePage })),
);
const ErrorPage = lazy(() =>
  import("./pages/ErrorPage").then((m) => ({ default: m.ErrorPage })),
);

function RouteLoader() {
  return (
    <div className="flex min-h-[240px] items-center justify-center text-sm text-slate-400">
      Loading view...
    </div>
  );
}

function ProtectedLayout({ children }: { children: (liveEvents: LiveEventMessage[]) => ReactNode }) {
  const { token, loading } = useAuth();
  const [liveEvents, setLiveEvents] = useState<LiveEventMessage[]>([]);

  const handleMessage = useCallback((msg: LiveEventMessage) => {
    setLiveEvents((prev) => [msg, ...prev.slice(0, 49)]);
  }, []);

  const wsConnected = useLiveSocket(token, handleMessage);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#08111e] text-sm text-slate-400">
        Initializing Aegis-AI...
      </div>
    );
  }
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return (
    <AppShell wsConnected={wsConnected}>
      <Suspense fallback={<RouteLoader />}>{children(liveEvents)}</Suspense>
    </AppShell>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<RouteLoader />}>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/dashboard"
              element={
                <ProtectedLayout>
                  {(liveEvents) => <DashboardPage liveEvents={liveEvents} />}
                </ProtectedLayout>
              }
            />
            <Route
              path="/incidents/:id"
              element={<ProtectedLayout>{() => <IncidentDetailPage />}</ProtectedLayout>}
            />
            <Route
              path="/sensors"
              element={<ProtectedLayout>{() => <SensorsPage />}</ProtectedLayout>}
            />
            <Route
              path="/upload"
              element={<ProtectedLayout>{() => <UploadPage />}</ProtectedLayout>}
            />
            <Route
              path="/resources"
              element={<ProtectedLayout>{() => <ResourcesPage />}</ProtectedLayout>}
            />
            <Route
              path="/audit"
              element={<ProtectedLayout>{() => <AuditLogPage />}</ProtectedLayout>}
            />
            <Route
              path="/access-requests"
              element={<ProtectedLayout>{() => <AccessRequestsPage />}</ProtectedLayout>}
            />
            <Route
              path="/rag"
              element={<ProtectedLayout>{() => <RagQueryPage />}</ProtectedLayout>}
            />
            <Route
              path="/style-guide"
              element={<ProtectedLayout>{() => <StyleGuidePage />}</ProtectedLayout>}
            />
            <Route path="*" element={<ErrorPage />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
