"use client";

import { useState, type ReactNode } from "react";
import { safeError } from "../lib/api/errors";
import { useAuth } from "../features/auth/auth-provider";
import { LoginForm } from "../features/auth/login-form";
import { Sidebar } from "./sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  const { status, error, logout, retry } = useAuth();
  const [logoutError, setLogoutError] = useState<string | null>(null);
  if (status === "checking") return <p className="auth-status" role="status">Checking secure session…</p>;
  if (status === "unauthenticated") return <LoginForm />;
  if (status === "unavailable") {
    return (
      <main className="auth-status">
        <p role="alert">{error}</p>
        <button className="control-button" type="button" onClick={() => void retry()}>Retry</button>
      </main>
    );
  }

  async function signOut() {
    setLogoutError(null);
    try {
      await logout();
    } catch (reason) {
      setLogoutError(safeError(reason));
    }
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Sidebar />
      <div className="app-body">
        <header className="topbar">
          <div className="topbar-context">Settlement reconciliation platform</div>
          <div className="topbar-trust">
            <span className="mode-label"><span className="mode-dot" aria-hidden="true" />Test Mode</span>
            <span className="trust-labels">Secure <i aria-hidden="true">•</i> Private <i aria-hidden="true">•</i> You stay in control</span>
            <button className="control-button" type="button" onClick={() => void signOut()}>Sign out</button>
          </div>
        </header>
        {logoutError && <p role="alert" className="notice-error">{logoutError}</p>}
        <main id="main-content" className="main-content" tabIndex={-1}>{children}</main>
      </div>
    </div>
  );
}
