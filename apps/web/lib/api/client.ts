import { ApiError, responseError } from "./errors";
// NEXT_PUBLIC_API_BASE_URL is consumed by next.config.ts. Same-origin rewrites
// avoid requiring cross-origin access from the backend and work in production.
let csrfToken: string | null = null;

function errorCode(body: unknown): string {
  const value = body as { code?: unknown; detail?: { code?: unknown } };
  return typeof value?.code === "string"
    ? value.code
    : typeof value?.detail?.code === "string"
      ? value.detail.code
      : "API_UNAVAILABLE";
}

async function getCsrfToken(): Promise<string> {
  const response = await fetch("/api/auth/csrf", {
    method: "GET",
    cache: "no-store",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw responseError(response.status, errorCode(body));
  }
  const body: unknown = await response.json();
  if (
    typeof body !== "object" ||
    body === null ||
    !("csrf_token" in body) ||
    typeof body.csrf_token !== "string"
  ) {
    throw new ApiError("INVALID_RESPONSE", "The authentication response was invalid.");
  }
  csrfToken = body.csrf_token;
  return csrfToken;
}

function rememberCsrfToken(body: unknown): void {
  if (
    typeof body === "object" &&
    body !== null &&
    "csrf_token" in body &&
    typeof body.csrf_token === "string"
  ) {
    csrfToken = body.csrf_token;
  }
}

function markUnauthenticated(): void {
  csrfToken = null;
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("reconra:unauthorized"));
  }
}

function timeoutFor(path: string): number {
  return path === "/health" ? 15000 : 90000;
}

export async function request(
  path: string,
  method = "GET",
  text = false,
): Promise<unknown> {
  try {
    const response = await checkedFetch(path, {
      method,
      headers: { Accept: text ? "text/csv" : "application/json" },
    });
    if (response.status === 204) return undefined;
    if (text) return await response.text();
    try {
      const body: unknown = await response.json();
      rememberCsrfToken(body);
      return body;
    } catch {
      throw new ApiError(
        "INVALID_RESPONSE",
        "The engine returned an invalid response. Please refresh the run.",
      );
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      "API_UNAVAILABLE",
      "Reconciliation engine is unavailable. Please retry shortly.",
    );
  }
}

async function checkedFetch(path: string, init: RequestInit): Promise<Response> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutFor(path));
  try {
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      headers.set("X-CSRF-Token", csrfToken ?? (await getCsrfToken()));
    }
    const response = await fetch(`/api${path}`, {
      ...init,
      headers,
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      if (response.status === 401) markUnauthenticated();
      if (response.status === 403 && errorCode(body) === "CSRF_INVALID") csrfToken = null;
      throw responseError(response.status, errorCode(body));
    }
    return response;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError("API_UNAVAILABLE", "Reconciliation engine is unavailable. Please retry shortly.");
  } finally {
    clearTimeout(timeout);
  }
}

export async function requestForm(path: string, form: FormData): Promise<unknown> {
  const response = await checkedFetch(path, { method: "POST", body: form, headers: { Accept: "application/json" } });
  try {
    const body: unknown = await response.json();
    rememberCsrfToken(body);
    return body;
  } catch {
    throw new ApiError("INVALID_RESPONSE", "The engine returned an invalid response. Please retry.");
  }
}

export async function requestJson(path: string, body?: unknown): Promise<unknown> {
  const response = await checkedFetch(path, { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  try {
    const result: unknown = await response.json();
    rememberCsrfToken(result);
    return result;
  } catch {
    throw new ApiError("INVALID_RESPONSE", "The engine returned an invalid response. Please retry.");
  }
}

export async function requestBlob(path: string): Promise<Blob> {
  return (await checkedFetch(path, { headers: { Accept: "application/octet-stream" } })).blob();
}
