"use client";

import { ReactNode, useCallback, useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";

/** Fetch `path` (which should encode all query inputs) and re-fetch whenever it changes. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function useApi<T>(path: string | null, _deps?: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    api<T>(path).then(
      (d) => {
        if (cancelled) return;
        setData(d);
        setError(null);
        setLoading(false);
      },
      (e) => {
        if (cancelled) return;
        setError(e instanceof ApiError ? e.message : "Unexpected error");
        setLoading(false);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [path, nonce]);
  const reload = useCallback(() => {
    setLoading(true);
    setNonce((n) => n + 1);
  }, []);
  return { data, error, loading, reload, setData };
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-line bg-surface ${className}`}>{children}</div>;
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card className="p-4">
      <div className="text-xs font-semibold text-muted">{label}</div>
      <div className="mt-2 text-2xl font-bold tabular-nums text-ink">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </Card>
  );
}

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "outline"; size?: "sm" | "md" };
export function Button({ variant = "primary", size = "md", className = "", ...p }: BtnProps) {
  const base = "inline-flex items-center justify-center gap-1.5 rounded-md font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-royal";
  const sizes = size === "sm" ? "h-8 px-3 text-xs" : "h-10 px-4 text-sm";
  const variants = {
    primary: "bg-royal text-white hover:bg-royal/90",
    outline: "border border-line bg-surface text-ink hover:bg-alt",
    ghost: "text-royal hover:bg-royal/10",
    danger: "bg-danger text-white hover:bg-danger/90",
  };
  return <button className={`${base} ${sizes} ${variants[variant]} ${className}`} {...p} />;
}

const tones: Record<string, string> = {
  verified: "bg-emerald/10 text-emerald",
  active: "bg-emerald/10 text-emerald",
  succeeded: "bg-emerald/10 text-emerald",
  resolved: "bg-emerald/10 text-emerald",
  published: "bg-emerald/10 text-emerald",
  ok: "bg-emerald/10 text-emerald",
  pending: "bg-gold/15 text-[#9a742a]",
  new: "bg-royal/10 text-royal",
  open: "bg-royal/10 text-royal",
  in_progress: "bg-royal/10 text-royal",
  draft: "bg-alt text-muted",
  rejected: "bg-danger/10 text-danger",
  error: "bg-danger/10 text-danger",
  refused: "bg-danger/10 text-danger",
  demo: "bg-danger/10 text-danger",
};
export function Badge({ value }: { value: string | boolean | null | undefined }) {
  const v = String(value ?? "—");
  return <span className={`inline-flex rounded px-2 py-0.5 text-xs font-semibold ${tones[v] ?? "bg-alt text-muted"}`}>{titleCaseSafe(v)}</span>;
}
const titleCaseSafe = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export function Table<T>({ rows, columns, empty = "No records", onRow }: {
  rows: T[];
  columns: { key: string; label: string; render?: (r: T) => ReactNode; className?: string }[];
  empty?: string;
  onRow?: (r: T) => void;
}) {
  if (!rows.length) return <Empty text={empty} />;
  return (
    <Card className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead>
          <tr className="border-b border-line bg-alt/60">
            {columns.map((c) => (
              <th key={c.key} className="whitespace-nowrap px-4 py-2.5 text-xs font-semibold text-muted">{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={i}
              onClick={onRow ? () => onRow(r) : undefined}
              className={`border-b border-line last:border-0 ${onRow ? "cursor-pointer hover:bg-alt/60" : ""}`}
            >
              {columns.map((c) => (
                <td key={c.key} className={`px-4 py-2.5 align-top text-ink ${c.className ?? ""}`}>
                  {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function Empty({ text }: { text: string }) {
  return <Card className="p-10 text-center text-sm text-muted">{text}</Card>;
}

export function Loading() {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-12 animate-pulse rounded-lg bg-line/60" />
      ))}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Card className="flex items-center justify-between gap-4 border-danger/30 bg-danger/5 p-4 text-sm text-danger" >
      <span role="alert">{message}</span>
      {onRetry && <Button size="sm" variant="outline" onClick={onRetry}>Retry</Button>}
    </Card>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-semibold text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "h-10 w-full rounded-md border border-line bg-surface px-3 text-sm text-ink outline-none focus:border-royal focus:ring-2 focus:ring-royal/20";

export function Modal({ title, open, onClose, children, footer }: { title: string; open: boolean; onClose: () => void; children: ReactNode; footer?: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-navy/50 p-4 pt-16" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-xl rounded-lg bg-surface shadow-xl" onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-lg font-bold text-ink">{title}</h2>
          <button aria-label="Close" className="text-muted hover:text-ink" onClick={onClose}>✕</button>
        </div>
        <div className="max-h-[70vh] space-y-4 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

let toastHandler: (msg: string, error?: boolean) => void = () => {};
export const toast = (msg: string, error = false) => toastHandler(msg, error);

export function Toaster() {
  const [t, setT] = useState<{ msg: string; error: boolean } | null>(null);
  useEffect(() => {
    toastHandler = (msg, error = false) => {
      setT({ msg, error });
      setTimeout(() => setT(null), 3500);
    };
  }, []);
  if (!t) return null;
  return (
    <div role="status" className={`fixed bottom-5 right-5 z-[60] rounded-md px-4 py-3 text-sm font-medium text-white shadow-lg ${t.error ? "bg-danger" : "bg-navy"}`}>
      {t.msg}
    </div>
  );
}

/** Run a mutation, show a toast, and return whether it succeeded. */
export async function act(fn: () => Promise<unknown>, success?: string): Promise<boolean> {
  try {
    await fn();
    if (success) toast(success);
    return true;
  } catch (e) {
    toast(e instanceof ApiError ? e.message : "Unexpected error", true);
    return false;
  }
}
