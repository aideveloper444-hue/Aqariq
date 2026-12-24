// Thin API client for the Aqariq backend. Tokens live in sessionStorage (cleared when the tab closes);
// the strict CSP in next.config.ts limits script sources to reduce XSS exposure.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
/** Path this portal is served under (must match next.config.ts). Needed for static assets such as images. */
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "/admin";
/** The investor app on the same origin; everyone signs in there and is routed by role. */
export const USER_APP_URL = process.env.NEXT_PUBLIC_USER_APP_URL ?? "/";

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string) {
    super(message);
  }
}

type Tokens = { access_token: string; refresh_token: string };

const store = {
  get(): Tokens | null {
    try {
      const raw = sessionStorage.getItem("aq_tokens");
      return raw ? (JSON.parse(raw) as Tokens) : null;
    } catch {
      return null;
    }
  },
  set(t: Tokens | null) {
    try {
      if (t) sessionStorage.setItem("aq_tokens", JSON.stringify(t));
      else sessionStorage.removeItem("aq_tokens");
    } catch {
      /* storage unavailable */
    }
  },
};

let refreshing: Promise<boolean> | null = null;
let onSignedOut: () => void = () => {};
export const setSignedOutHandler = (fn: () => void) => (onSignedOut = fn);

async function refresh(): Promise<boolean> {
  const t = store.get();
  if (!t) return false;
  const res = await fetch(`${API_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: t.refresh_token }),
  });
  if (!res.ok) {
    store.set(null);
    return false;
  }
  store.set(await res.json());
  return true;
}

function errorMessage(body: unknown, status: number): { message: string; code?: string } {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return { message: d };
    if (Array.isArray(d) && d.length) {
      const first = d[0] as { loc?: unknown[]; msg?: string };
      const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
      return { message: `${field ? field.replace(/_/g, " ") + ": " : ""}${first.msg ?? "Invalid input"}` };
    }
    if (d && typeof d === "object") {
      const o = d as { message?: string; code?: string };
      return { message: o.message ?? `Request failed (${status})`, code: o.code };
    }
  }
  return { message: status === 429 ? "Too many requests — please wait." : `Request failed (${status})` };
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown; raw?: boolean } = {}): Promise<T> {
  const doFetch = () => {
    const headers = new Headers(init.headers);
    const t = store.get();
    if (t) headers.set("Authorization", `Bearer ${t.access_token}`);
    if (init.json !== undefined) headers.set("Content-Type", "application/json");
    return fetch(`${API_URL}${path}`, {
      ...init,
      headers,
      body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
    });
  };
  let res: Response;
  try {
    res = await doFetch();
    if (res.status === 401 && store.get()) {
      refreshing ??= refresh().finally(() => (refreshing = null));
      if (await refreshing) res = await doFetch();
      else {
        onSignedOut();
        throw new ApiError("Your session has expired. Please sign in again.", 401);
      }
    }
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw new ApiError("Cannot reach the Aqariq API.", 0);
  }
  if (res.status === 204) return undefined as T;
  if (init.raw) {
    if (!res.ok) throw new ApiError(`Request failed (${res.status})`, res.status);
    return (await res.text()) as T;
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const { message, code } = errorMessage(body, res.status);
    throw new ApiError(message, res.status, code);
  }
  return body as T;
}

export async function login(email: string, password: string) {
  const res = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  }).catch(() => {
    throw new ApiError("Cannot reach the Aqariq API.", 0);
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const { message, code } = errorMessage(body, res.status);
    throw new ApiError(message, res.status, code);
  }
  store.set(body as Tokens);
}

export async function logout() {
  const t = store.get();
  store.set(null);
  if (t) {
    await fetch(`${API_URL}/auth/logout`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: t.refresh_token }),
    }).catch(() => undefined);
  }
}

export const hasSession = () => store.get() !== null;

/** A regular investor account signed in here: move the session to the investor app (same tab, same origin). */
export function handoffToUserApp() {
  const t = store.get();
  try {
    if (t) sessionStorage.setItem("aq_handoff", JSON.stringify(t)); // read once by mobile/lib/core/portal_web.dart
  } catch {
    /* storage unavailable: the user signs in again there */
  }
  store.set(null);
  window.location.assign(USER_APP_URL);
}

/** Back to the shared sign-in page of the investor app. */
export const goToSignIn = () =>
  // The investor app is a separate application on this origin, not a Next.js route.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`${USER_APP_URL}#/signin`);

export const fmtAED = (v: unknown) => {
  const n = typeof v === "number" ? v : Number(v);
  return v === null || v === undefined || Number.isNaN(n) ? "—" : `AED ${Math.round(n).toLocaleString("en")}`;
};
export const fmtDate = (v: unknown) => (v ? new Date(String(v)).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "—");
export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
