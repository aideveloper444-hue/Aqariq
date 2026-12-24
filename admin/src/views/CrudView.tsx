"use client";

import { ReactNode, useState } from "react";
import { api } from "@/lib/api";
import { Badge, Button, ErrorBox, Field, Loading, Modal, PageHeader, Table, act, inputCls, useApi } from "@/components/ui";

export type FieldDef = {
  key: string;
  label: string;
  type?: "text" | "number" | "date" | "textarea" | "select" | "list" | "checkbox";
  options?: { value: string; label: string }[];
  required?: boolean;
  hint?: string;
};

type Row = Record<string, unknown> & { id: string };

/** Generic list + create/edit form for simple admin entities. */
export function CrudView({ title, subtitle, endpoint, fields, columns, canWrite, toPayload }: {
  title: string;
  subtitle?: string;
  endpoint: string;
  fields: FieldDef[];
  columns: { key: string; label: string; render?: (r: Row) => ReactNode }[];
  canWrite: boolean;
  toPayload?: (v: Record<string, unknown>) => Record<string, unknown>;
}) {
  const { data, error, loading, reload } = useApi<Row[]>(endpoint);
  const [editing, setEditing] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!editing) return;
    const values: Record<string, unknown> = {};
    for (const f of fields) {
      let v = editing[f.key];
      if (f.type === "number") v = v === "" || v === undefined || v === null ? null : Number(v);
      if (f.type === "list") v = typeof v === "string" ? v.split("\n").map((s) => s.trim()).filter(Boolean) : v ?? [];
      if ((f.type === "date" || f.type === "text" || f.type === "textarea" || f.type === "select") && v === "") v = null;
      values[f.key] = v;
    }
    const payload = toPayload ? toPayload(values) : values;
    setBusy(true);
    const id = editing.id as string | undefined;
    const ok = await act(
      () => api(id ? `${endpoint}/${id}` : endpoint, { method: id ? "PUT" : "POST", json: payload }),
      id ? "Saved" : "Created",
    );
    setBusy(false);
    if (ok) {
      setEditing(null);
      reload();
    }
  };

  return (
    <>
      <PageHeader title={title} subtitle={subtitle} actions={canWrite && <Button onClick={() => setEditing({})}>Add new</Button>} />
      {error ? <ErrorBox message={error} onRetry={reload} /> : loading && !data ? <Loading /> : (
        <Table
          rows={data ?? []}
          columns={columns.map((c) => ({ ...c, render: c.render ?? ((r: Row) => (c.key.endsWith("status") ? <Badge value={String(r[c.key])} /> : String(r[c.key] ?? "—"))) }))}
          onRow={canWrite ? (r) => setEditing({ ...r }) : undefined}
        />
      )}
      <Modal
        title={editing?.id ? `Edit ${title.replace(/s$/, "").toLowerCase()}` : `New ${title.replace(/s$/, "").toLowerCase()}`}
        open={editing !== null}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button variant="outline" onClick={() => setEditing(null)}>Cancel</Button>
            <Button onClick={save} disabled={busy}>{busy ? "Saving…" : "Save"}</Button>
          </>
        }
      >
        {editing && fields.map((f) => (
          <Field key={f.key} label={f.label + (f.required ? " *" : "")} hint={f.hint}>
            {f.type === "textarea" || f.type === "list" ? (
              <textarea
                className={`${inputCls} h-24 py-2`}
                value={f.type === "list" && Array.isArray(editing[f.key]) ? (editing[f.key] as string[]).join("\n") : String(editing[f.key] ?? "")}
                onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })}
              />
            ) : f.type === "select" ? (
              <select className={inputCls} value={String(editing[f.key] ?? "")} onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })}>
                <option value="">—</option>
                {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : f.type === "checkbox" ? (
              <input type="checkbox" checked={Boolean(editing[f.key])} onChange={(e) => setEditing({ ...editing, [f.key]: e.target.checked })} />
            ) : (
              <input
                className={inputCls}
                type={f.type ?? "text"}
                required={f.required}
                value={String(editing[f.key] ?? "")}
                onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })}
              />
            )}
          </Field>
        ))}
      </Modal>
    </>
  );
}

export const verificationOptions = ["pending", "verified", "unverified", "rejected"].map((v) => ({ value: v, label: v }));
