// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";

afterEach(() => vi.unstubAllGlobals());
it("obtains a fresh CSRF cookie after logout before signing in again", async () => {
  vi.resetModules();
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrf_token: "pre-one" })),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrf_token: "session-one" })),
    )
    .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true })))
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrf_token: "pre-two" })),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrf_token: "session-two" })),
    );
  vi.stubGlobal("fetch", fetch);
  const { api, send } = await import("./api");
  await api(
    "/api/auth/login",
    send("POST", { email: "a@example.test", password: "test" }),
  );
  await api("/api/auth/logout", send("POST"));
  await api(
    "/api/auth/login",
    send("POST", { email: "a@example.test", password: "test" }),
  );
  expect(
    fetch.mock.calls.filter(([path]) => path === "/api/auth/csrf").length,
  ).toBe(2);
  expect(new Headers(fetch.mock.calls[4][1].headers).get("X-CSRF-Token")).toBe(
    "pre-two",
  );
});
