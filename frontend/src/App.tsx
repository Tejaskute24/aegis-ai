import { useCallback, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { useLiveSocket, type LiveEventMessage } from "./hooks/useLiveSocket";
import { AppShell } from "./components/AppShell";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { SensorsPage } from "./pages/SensorsPage";
import { UploadPage } from "./pages/UploadPage";
import { ResourcesPage } from "./pages/ResourcesPage";
import { AuditLogPage } from "./pages/AuditLogPage";
import { AccessRequestsPage } from "./pages/AccessRequestsPage";
import { RagQueryPage } from "./pages/RagQueryPage";
import { StyleGuidePage } from "./pages/StyleGuidePage";
import { ErrorPage } from "./pages/ErrorPage";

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
  return <AppShell wsConnected={wsConnected}>{children(liveEvents)}</AppShell>;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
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
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
