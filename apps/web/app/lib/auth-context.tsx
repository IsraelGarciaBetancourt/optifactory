"use client";

/**
 * AuthContext – gestiona el estado de autenticación global.
 *
 * - Persiste tokens en localStorage con clave "auth_tokens"
 * - Refresca el access token automáticamente antes de que expire
 * - Expone login(), logout() y user para toda la app
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface AuthUser {
  id: string;
  email: string;
  username: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
}

interface StoredTokens {
  access_token: string;
  refresh_token: string;
  expires_at: number; // epoch ms
}

interface AuthState {
  user: AuthUser | null;
  isLoading: boolean;
  isAuthenticated: boolean;
}

interface AuthContextValue extends AuthState {
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

// ── Context ───────────────────────────────────────────────────────────────────

const AuthContext = createContext<AuthContextValue | null>(null);

const STORAGE_KEY = "auth_tokens";
const REFRESH_BUFFER_MS = 60_000; // refresh 1 min before expiry

// ── Helpers ───────────────────────────────────────────────────────────────────

function loadStoredTokens(): StoredTokens | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as StoredTokens;
  } catch {
    return null;
  }
}

function saveTokens(tokens: StoredTokens): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens));
}

function clearTokens(): void {
  localStorage.removeItem(STORAGE_KEY);
}

async function fetchMe(accessToken: string): Promise<AuthUser> {
  const res = await fetch(`${API}/auth/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) throw new Error("unauthorized");
  return res.json() as Promise<AuthUser>;
}

// ── Provider ──────────────────────────────────────────────────────────────────

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({
    user: null,
    isLoading: true,
    isAuthenticated: false,
  });

  const refreshTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // ── refresh logic ──────────────────────────────────────────────────────────

  const refreshTokens = useCallback(async (currentTokens: StoredTokens): Promise<StoredTokens | null> => {
    try {
      const res = await fetch(`${API}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: currentTokens.refresh_token }),
      });
      if (!res.ok) return null;
      const data = await res.json() as { access_token: string; refresh_token: string; expires_in: number };
      const newTokens: StoredTokens = {
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        expires_at: Date.now() + data.expires_in * 1000,
      };
      saveTokens(newTokens);
      return newTokens;
    } catch {
      return null;
    }
  }, []);

  const scheduleRefresh = useCallback((tokens: StoredTokens, onRefreshed: (t: StoredTokens) => void) => {
    if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current);
    const delay = Math.max(tokens.expires_at - Date.now() - REFRESH_BUFFER_MS, 5_000);
    refreshTimerRef.current = setTimeout(async () => {
      const newTokens = await refreshTokens(tokens);
      if (newTokens) {
        onRefreshed(newTokens);
        scheduleRefresh(newTokens, onRefreshed);
      } else {
        clearTokens();
        setState({ user: null, isLoading: false, isAuthenticated: false });
      }
    }, delay);
  }, [refreshTokens]);

  // ── bootstrap on mount ─────────────────────────────────────────────────────

  useEffect(() => {
    let cancelled = false;

    async function init() {
      const stored = loadStoredTokens();
      if (!stored) {
        setState({ user: null, isLoading: false, isAuthenticated: false });
        return;
      }

      // Refresh proactively if close to expiry
      let tokens = stored;
      if (Date.now() >= tokens.expires_at - REFRESH_BUFFER_MS) {
        const refreshed = await refreshTokens(stored);
        if (!refreshed) {
          clearTokens();
          if (!cancelled) setState({ user: null, isLoading: false, isAuthenticated: false });
          return;
        }
        tokens = refreshed;
      }

      try {
        const user = await fetchMe(tokens.access_token);
        if (!cancelled) {
          setState({ user, isLoading: false, isAuthenticated: true });
          scheduleRefresh(tokens, (newT) => {
            fetchMe(newT.access_token).then((u) => {
              setState({ user: u, isLoading: false, isAuthenticated: true });
            }).catch(() => {
              clearTokens();
              setState({ user: null, isLoading: false, isAuthenticated: false });
            });
          });
        }
      } catch {
        clearTokens();
        if (!cancelled) setState({ user: null, isLoading: false, isAuthenticated: false });
      }
    }

    init();
    return () => { cancelled = true; };
  }, [refreshTokens, scheduleRefresh]);

  // ── login ──────────────────────────────────────────────────────────────────

  const login = useCallback(async (username: string, password: string) => {
    const res = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({})) as { detail?: string };
      throw new Error(err.detail ?? "Credenciales inválidas");
    }

    const data = await res.json() as { access_token: string; refresh_token: string; expires_in: number };
    const tokens: StoredTokens = {
      access_token: data.access_token,
      refresh_token: data.refresh_token,
      expires_at: Date.now() + data.expires_in * 1000,
    };
    saveTokens(tokens);

    const user = await fetchMe(tokens.access_token);
    setState({ user, isLoading: false, isAuthenticated: true });
    scheduleRefresh(tokens, (newT) => {
      fetchMe(newT.access_token).then((u) => {
        setState({ user: u, isLoading: false, isAuthenticated: true });
      }).catch(() => {
        clearTokens();
        setState({ user: null, isLoading: false, isAuthenticated: false });
      });
    });
  }, [scheduleRefresh]);

  // ── logout ─────────────────────────────────────────────────────────────────

  const logout = useCallback(async () => {
    const stored = loadStoredTokens();
    if (stored) {
      try {
        await fetch(`${API}/auth/logout`, {
          method: "POST",
          headers: { Authorization: `Bearer ${stored.access_token}` },
        });
      } catch { /* best-effort */ }
    }
    if (refreshTimerRef.current) clearTimeout(refreshTimerRef.current);
    clearTokens();
    setState({ user: null, isLoading: false, isAuthenticated: false });
  }, []);

  return (
    <AuthContext.Provider value={{ ...state, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

// ── Hook ───────────────────────────────────────────────────────────────────────

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within <AuthProvider>");
  return ctx;
}
