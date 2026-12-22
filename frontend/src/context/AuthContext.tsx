import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { supabase } from "../lib/supabase";
import { api } from "../lib/api";
import type { UserRole } from "../types/api";

interface AuthState {
  token: string | null;
  email: string | null;
  role: UserRole;
  loading: boolean;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  requestAccess: (
    fullName: string,
    email: string,
    password: string,
    requestedRole: UserRole,
  ) => Promise<void>;
  signInWithToken: (jwt: string, email?: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);
const TOKEN_STORAGE_KEY = "aegis_access_token";
const EMAIL_STORAGE_KEY = "aegis_user_email";
const ROLE_STORAGE_KEY = "aegis_user_role";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_STORAGE_KEY));
  const [email, setEmail] = useState<string | null>(() => localStorage.getItem(EMAIL_STORAGE_KEY));
  const [role, setRole] = useState<UserRole>(() => {
    const saved = localStorage.getItem(ROLE_STORAGE_KEY);
    return saved === "commander" ? "commander" : "viewer";
  });
  const [loading, setLoading] = useState(true);

  async function detectRole(activeToken: string) {
    // Check /audit in the background to infer commander vs viewer role against backend RBAC
    try {
      await api.listAudit(activeToken, 1, 0);
      setRole("commander");
      localStorage.setItem(ROLE_STORAGE_KEY, "commander");
    } catch {
      setRole("viewer");
      localStorage.setItem(ROLE_STORAGE_KEY, "viewer");
    }
  }

  useEffect(() => {
    let active = true;
    async function init() {
      if (supabase) {
        const { data } = await supabase.auth.getSession();
        const session = data.session;
        if (session && active) {
          setToken(session.access_token);
          setEmail(session.user.email ?? null);
          localStorage.setItem(TOKEN_STORAGE_KEY, session.access_token);
          if (session.user.email) localStorage.setItem(EMAIL_STORAGE_KEY, session.user.email);
          // Do not block initial render on backend cold start
          void detectRole(session.access_token);
        }
      } else if (token) {
        void detectRole(token);
      }
      if (active) setLoading(false);
    }
    void init();

    if (supabase) {
      const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
        if (session) {
          setToken(session.access_token);
          setEmail(session.user.email ?? null);
          localStorage.setItem(TOKEN_STORAGE_KEY, session.access_token);
          if (session.user.email) localStorage.setItem(EMAIL_STORAGE_KEY, session.user.email);
          void detectRole(session.access_token);
        } else {
          setToken(null);
          setEmail(null);
          setRole("viewer");
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          localStorage.removeItem(EMAIL_STORAGE_KEY);
        }
      });
      return () => {
        active = false;
        sub.subscription.unsubscribe();
      };
    }
    return () => {
      active = false;
    };
  }, []);

  async function signInWithPassword(userEmail: string, password: string) {
    if (!supabase) {
      throw new Error(
        "Supabase Auth is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env.local, or paste a JWT token.",
      );
    }
    const { data, error } = await supabase.auth.signInWithPassword({
      email: userEmail,
      password,
    });
    if (error || !data.session) {
      throw new Error(error?.message || "Sign-in failed.");
    }
    setToken(data.session.access_token);
    setEmail(data.user.email ?? userEmail);
    localStorage.setItem(TOKEN_STORAGE_KEY, data.session.access_token);
    localStorage.setItem(EMAIL_STORAGE_KEY, data.user.email ?? userEmail);
    await detectRole(data.session.access_token);
  }

  async function requestAccess(
    fullName: string,
    userEmail: string,
    password: string,
    requestedRole: UserRole,
  ) {
    if (!supabase) {
      throw new Error("Supabase Auth is not configured.");
    }
    const { data, error } = await supabase.auth.signUp({
      email: userEmail.trim(),
      password,
      options: {
        data: {
          full_name: fullName.trim(),
          requested_role: requestedRole,
        },
      },
    });
    if (error) {
      throw new Error(error.message);
    }
    // Keep newly registered user signed out until a commander approves their profile
    if (data.session) {
      await supabase.auth.signOut();
    }
  }

  async function signInWithToken(jwt: string, userEmail?: string) {
    const clean = jwt.trim();
    // Validate token immediately against backend /incidents
    await api.listIncidents(clean, 1, 0);
    setToken(clean);
    setEmail(userEmail ?? "JWT Session");
    localStorage.setItem(TOKEN_STORAGE_KEY, clean);
    localStorage.setItem(EMAIL_STORAGE_KEY, userEmail ?? "JWT Session");
    await detectRole(clean);
  }

  async function signOut() {
    if (supabase) {
      await supabase.auth.signOut();
    }
    setToken(null);
    setEmail(null);
    setRole("viewer");
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(EMAIL_STORAGE_KEY);
  }

  return (
    <AuthContext.Provider
      value={{
        token,
        email,
        role,
        loading,
        signInWithPassword,
        requestAccess,
        signInWithToken,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
