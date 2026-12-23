import assert from "node:assert/strict";
import test from "node:test";

import { requestForm, requestJson } from "../lib/api/client";
import { ApiError } from "../lib/api/errors";

test("form and JSON requests preserve nested backend error codes", async () => {
  const originalFetch = globalThis.fetch;
  const requests: { input: RequestInfo | URL; init: RequestInit }[] = [];
  globalThis.fetch = (async (input, init) => {
    const request = init ?? {};
    requests.push({ input, init: request });
    if (String(input) === "/api/auth/csrf") {
      return new Response(JSON.stringify({ csrf_token: "test-csrf" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(JSON.stringify({ detail: { code: "IMPORT_VALIDATION_FAILED" } }), {
      status: 422,
      headers: { "content-type": "application/json" },
    });
  }) as typeof fetch;

  try {
    await assert.rejects(
      () => requestForm("/import/inspect", new FormData()),
      (error: unknown) => error instanceof ApiError && error.code === "IMPORT_VALIDATION_FAILED",
    );
    await assert.rejects(
      () => requestJson("/import/example/validate", {}),
      (error: unknown) => error instanceof ApiError && error.code === "IMPORT_VALIDATION_FAILED",
    );
    const writes = requests.filter(({ input }) => String(input) !== "/api/auth/csrf");
    assert.equal(writes.length, 2);
    assert.ok(writes.every(({ init }) => init.signal instanceof AbortSignal));
    assert.ok(writes.every(({ init }) => new Headers(init.headers).get("X-CSRF-Token") === "test-csrf"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});
