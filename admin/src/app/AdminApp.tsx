"use client";

import { use, useCallback, useEffect, useState } from "react";
import { browser } from "react-dom";
import Image from "next/image";
import { ApiError, BASE_PATH, USER_APP_URL, api, goToSignIn, handoffToUserApp, hasSession, login, logout, setSignedOutHandler } from "@/lib/api";
import { Button, Field, Toaster, inputCls } from "@/components/ui";
import { VIEWS, type Me } from "@/views/registry";

export default function AdminApp() {
  use(browser("The admin session is stored in sessionStorage."));
  const [me, setMe] = useState<Me | null>(null);
  const [checking, setChecking] = useState(hasSession());
  const [startupError, setStartupError] = useState<string | null>(null);
  const [view, setView] = useState(() => window.location.hash.replace("#/", "") || "overview");

  const loadMe = useCallback(() => {
    fetchMe().then(
      (m) => {
        if (m?.user.role === "user") return handoffToUserApp(); // investors belong in the app
        setMe(m);
        setChecking(false);
      },
      () => setChecking(false),
    );
  }, []);

  useEffect(() => {
    setSignedOutHandler(() => setMe(null));
    if (hasSession()) {
      fetchMe().then(
        (m) => {
          if (m?.user.role === "user") return handoffToUserApp();
          setMe(m);
          setChecking(false);
        },
        (e: unknown) => {
          setStartupError(e instanceof ApiError ? e.message : "Unexpected error");
          setChecking(false);
        },
      );
    }
    const onHash = () => setView(window.location.hash.replace("#/", "") || "overview");
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (checking) return <Splash />;
  if (!me) return <Login onSignedIn={loadMe} notice={startupError} />;
  if (me.perms.length === 0) {
    return (
      <Centered>
        <p className="text-sm text-muted">This account does not have access to the admin or partner portal.</p>
        <Button className="mt-4" variant="outline" onClick={async () => { await logout(); goToSignIn(); }}>Sign out</Button>
      </Centered>
    );
  }

  const allowed = VIEWS.filter((v) => v.perms.some((p) => me.perms.includes(p)));
  const current = allowed.find((v) => v.id === view) ?? allowed[0];
  const sections = [...new Set(allowed.map((v) => v.section))];
  const Current = current.component;

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-navy text-white lg:flex">
        <Brand />
        <nav className="flex-1 overflow-y-auto px-3 pb-6" aria-label="Admin sections">
          {sections.map((s) => (
            <div key={s} className="mt-5">
              <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-white/40">{s}</div>
              {allowed.filter((v) => v.section === s).map((v) => (
                <a
                  key={v.id}
                  href={`#/${v.id}`}
                  aria-current={v.id === current.id ? "page" : undefined}
                  className={`block rounded-md px-3 py-2 text-sm ${v.id === current.id ? "bg-white/10 font-semibold text-gold" : "text-white/75 hover:bg-white/5 hover:text-white"}`}
                >
                  {v.label}
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="border-t border-white/10 p-4 text-sm">
          <div className="truncate font-semibold">{me.user.full_name}</div>
          <div className="truncate text-xs text-white/50">{me.user.role.replace(/_/g, " ")}</div>
          <button className="mt-3 text-xs text-gold hover:underline" onClick={async () => { await logout(); goToSignIn(); }}>Sign out</button>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-3 lg:hidden">
          <Image src={`${BASE_PATH}/logo_mark.png`} alt="" width={30} height={28} />
          <select aria-label="Section" className={inputCls} value={current.id} onChange={(e) => (window.location.hash = `#/${e.target.value}`)}>
            {allowed.map((v) => <option key={v.id} value={v.id}>{v.section} · {v.label}</option>)}
          </select>
        </header>
        <main className="mx-auto max-w-7xl p-4 sm:p-8">
          <Current me={me} />
        </main>
      </div>
      <Toaster />
    </div>
  );
}

/** Loads the signed-in user and their effective permissions; null if not signed in. */
async function fetchMe(): Promise<Me | null> {
  try {
    const user = await api<Me["user"]>("/auth/me");
    let perms: string[] = [];
    if (user.role === "broker") perms = ["partner:inventory", "partner:leads"];
    else if (user.role === "developer") perms = ["partner:inventory", "partner:leads", "developer:projects"];
    else if (user.role !== "user") perms = (await api<{ my_permissions: string[] }>("/admin/overview")).my_permissions;
    return { user, perms };
  } catch (e) {
    // Unreachable API (status 0) is surfaced; an invalid session simply shows the sign-in form.
    if (e instanceof ApiError && e.status === 0) throw e;
    return null;
  }
}

function Brand() {
  return (
    <div className="flex items-center gap-3 px-6 py-6">
      <Image src={`${BASE_PATH}/logo_mark.png`} alt="Aqariq" width={38} height={36} priority />
      <div className="leading-tight">
        <div className="font-[family-name:var(--font-display)] text-sm font-extrabold tracking-[0.2em]">AQARIQ</div>
        <div className="text-xs text-gold">EstateAI Admin</div>
      </div>
    </div>
  );
}

function Splash() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-navy">
      <div className="h-6 w-6 animate-spin rounded-full border-2 border-gold border-t-transparent" aria-label="Loading" />
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-navy p-4">
      <div className="w-full max-w-sm rounded-xl bg-surface p-8 shadow-2xl">{children}</div>
    </div>
  );
}

function Login({ onSignedIn, notice }: { onSignedIn: () => void; notice?: string | null }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(notice ?? null);
  const [busy, setBusy] = useState(false);
  return (
    <Centered>
      <div className="mb-6 flex flex-col items-center text-center">
        <Image src={`${BASE_PATH}/logo_mark.png`} alt="" width={59} height={56} priority />
        <h1 className="mt-4 text-xl font-bold text-ink">Aqariq Admin & Partner Portal</h1>
        <p className="mt-1 text-sm text-muted">Sign in with your authorised account.</p>
      </div>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await login(email.trim(), password);
            onSignedIn();
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Sign-in failed");
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Email">
          <input className={inputCls} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <Button className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
      <p className="mt-6 text-center text-xs text-muted">
        Investor account? <a className="font-semibold text-navy hover:underline" href={USER_APP_URL}>Open the Aqariq app</a>
      </p>
    </Centered>
  );
}
