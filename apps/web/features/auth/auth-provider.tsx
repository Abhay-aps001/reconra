"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError } from "../../lib/api/errors";
import { authApi } from "./api";

type AuthStatus = "checking" | "authenticated" | "unauthenticated" | "unavailable";

interface AuthContextValue {
  status: AuthStatus;
  error: string | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  retry: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("checking");
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setStatus("checking");
    setError(null);
    try {
      await authApi.session();
      setStatus("authenticated");
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        setStatus("unauthenticated");
        return;
      }
      setStatus("unavailable");
      setError("Could not verify your session. Check the API connection and retry.");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    const onUnauthorized = () => {
      setStatus("unauthenticated");
      setError(null);
    };
    window.addEventListener("reconra:unauthorized", onUnauthorized);
    return () => window.removeEventListener("reconra:unauthorized", onUnauthorized);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    setError(null);
    await authApi.login(username, password);
    setStatus("authenticated");
  }, []);

  const logout = useCallback(async () => {
    await authApi.logout();
    setStatus("unauthenticated");
    setError(null);
  }, []);

  const value = useMemo(
    () => ({ status, error, login, logout, retry: refresh }),
    [status, error, login, logout, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("AuthProvider is required");
  return context;
}
