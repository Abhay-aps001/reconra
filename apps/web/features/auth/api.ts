import { request, requestJson } from "../../lib/api/client";

interface AuthResponse {
  authenticated: true;
  csrf_token: string;
}

function parseAuthResponse(value: unknown): AuthResponse {
  if (
    typeof value !== "object" ||
    value === null ||
    !("authenticated" in value) ||
    value.authenticated !== true ||
    !("csrf_token" in value) ||
    typeof value.csrf_token !== "string"
  ) {
    throw new Error("The authentication response was invalid.");
  }
  return { authenticated: true, csrf_token: value.csrf_token };
}

export const authApi = {
  session: async (): Promise<AuthResponse> =>
    parseAuthResponse(await request("/auth/session")),
  login: async (username: string, password: string): Promise<AuthResponse> =>
    parseAuthResponse(await requestJson("/auth/login", { username, password })),
  logout: () => request("/auth/logout", "POST"),
};
