"use client";

import { useEffect, useState, type FormEvent } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { safeError } from "../../lib/api/errors";
import { useAuth } from "./auth-provider";

export function LoginForm() {
  const { status, login } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (status === "authenticated" && pathname === "/login") router.replace("/");
  }, [pathname, router, status]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
      const next = searchParams.get("next");
      const current = `${pathname}${searchParams.size ? `?${searchParams.toString()}` : ""}`;
      const destination = next ?? (pathname === "/login" ? "/" : current);
      router.replace(destination.startsWith("/") && !destination.startsWith("//") ? destination : "/");
    } catch (reason) {
      setError(safeError(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-panel" aria-labelledby="login-title">
        <p className="eyebrow">Reconra · Secure access</p>
        <h1 id="login-title">Sign in to your workspace</h1>
        <p>Use the operator credentials configured for this Reconra server.</p>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="username">Username</label>
          <input
            id="username"
            name="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
          />
          <label htmlFor="password">Password</label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
          <button className="control-button primary" type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
          {error && <p role="alert" className="notice-error">{error}</p>}
        </form>
      </section>
    </main>
  );
}
