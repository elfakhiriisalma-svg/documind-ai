export type User = {
  id: string;
  name: string;
  email: string;
  role: "admin" | "user";
};
let csrf = "";
export async function securityToken() {
  const r = await fetch("/api/auth/csrf", { credentials: "same-origin" });
  if (!r.ok) throw new Error("Cannot reach the application.");
  csrf = (await r.json()).csrf_token;
  return csrf;
}
export async function api<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET" && !csrf) await securityToken();
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (method !== "GET") headers.set("X-CSRF-Token", csrf);
  const r = await fetch(path, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  const data = await r.json().catch(() => ({
    detail: "Unexpected response. Refresh saved status before retrying.",
  }));
  if (!r.ok) {
    if (r.status === 401) csrf = "";
    if (r.status === 401 && !path.startsWith("/api/auth/"))
      window.dispatchEvent(new Event("session-expired"));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check your input and try again.",
    );
  }
  if (data.csrf_token) csrf = data.csrf_token;
  if (path === "/api/auth/logout") csrf = "";
  return data;
}
export const send = (method: string, body?: unknown) => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});
export function formatDate(value: string | null | undefined) {
  return value ? new Date(value).toLocaleString() : "—";
}
export function stateName(s: string) {
  return (s || "pending").replaceAll("_", " ");
}
export function documentState(d: any) {
  if (
    d.status === "failed" ||
    d.classification_status === "failed" ||
    d.fields_status === "failed"
  )
    return "failed";
  if (d.status === "processing") return "processing";
  if (d.review_status === "approved") return "completed";
  if (
    ["needs_review", "classified"].includes(d.classification_status) ||
    ["pending_review", "in_review", "needs_review", "stale"].includes(
      d.review_status,
    )
  )
    return "needs_review";
  return "pending";
}
