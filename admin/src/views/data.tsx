"use client";

import { useState } from "react";
import { api, fmtDate, titleCase } from "@/lib/api";
import { Badge, Button, Card, ErrorBox, Field, Loading, PageHeader, Table, act, inputCls, toast, useApi } from "@/components/ui";
import { CrudView, verificationOptions } from "./CrudView";
import type { ViewProps } from "./registry";

type Rec = Record<string, unknown>;

export function Developers({ me }: ViewProps) {
  return (
    <CrudView
      title="Developers"
      subtitle="Developer profiles and verification. Only verified developers can send announcements."
      endpoint="/admin/developers"
      canWrite={me.perms.includes("developers:write")}
      fields={[
        { key: "name", label: "Name", required: true },
        { key: "slug", label: "Slug", required: true, hint: "lowercase-with-dashes" },
        { key: "description", label: "Description", type: "textarea" },
        { key: "website", label: "Website (https://)" },
        { key: "logo_url", label: "Logo URL (https://)" },
        { key: "established_year", label: "Established year", type: "number" },
        { key: "licence_number", label: "Licence number" },
        { key: "verification_status", label: "Verification", type: "select", options: verificationOptions },
      ]}
      columns={[
        { key: "name", label: "Name" },
        { key: "slug", label: "Slug" },
        { key: "established_year", label: "Est." },
        { key: "licence_number", label: "Licence" },
        { key: "verification_status", label: "Verification" },
      ]}
    />
  );
}

export function Brokers({ me }: ViewProps) {
  return (
    <CrudView
      title="Brokers"
      subtitle="Licensed brokerages. Leads are only routed to verified brokers."
      endpoint="/admin/brokers"
      canWrite={me.perms.includes("brokers:write")}
      fields={[
        { key: "company_name", label: "Company name", required: true },
        { key: "licence_number", label: "Licence number" },
        { key: "licence_authority", label: "Licensing authority" },
        { key: "licence_expiry", label: "Licence expiry", type: "date" },
        { key: "contact_email", label: "Contact email" },
        { key: "contact_phone", label: "Contact phone" },
        { key: "verification_status", label: "Verification", type: "select", options: verificationOptions },
      ]}
      columns={[
        { key: "company_name", label: "Company" },
        { key: "licence_number", label: "Licence" },
        { key: "licence_authority", label: "Authority" },
        { key: "licence_expiry", label: "Expiry" },
        { key: "verification_status", label: "Verification" },
      ]}
    />
  );
}

export function Projects({ me }: ViewProps) {
  const devs = useApi<Rec[]>("/admin/developers");
  const areas = useApi<Rec[]>("/admin/areas");
  const opts = (rows: Rec[] | null) => (rows ?? []).map((r) => ({ value: String(r.id), label: String(r.name) }));
  if (!devs.data || !areas.data) return <Loading />;
  const devName = Object.fromEntries((devs.data ?? []).map((d) => [d.id, d.name]));
  return (
    <CrudView
      title="Projects"
      endpoint="/admin/projects"
      canWrite={me.perms.includes("projects:write")}
      fields={[
        { key: "name", label: "Name", required: true },
        { key: "slug", label: "Slug", required: true },
        { key: "developer_id", label: "Developer", type: "select", options: opts(devs.data), required: true },
        { key: "area_id", label: "Area", type: "select", options: opts(areas.data), required: true },
        { key: "status", label: "Status", type: "select", required: true,
          options: ["announced", "under_construction", "completed", "on_hold"].map((v) => ({ value: v, label: titleCase(v) })) },
        { key: "launch_date", label: "Launch date", type: "date" },
        { key: "expected_completion", label: "Expected completion", type: "date" },
        { key: "actual_completion", label: "Actual completion", type: "date" },
        { key: "latitude", label: "Latitude", type: "number" },
        { key: "longitude", label: "Longitude", type: "number" },
        { key: "description", label: "Description", type: "textarea" },
        { key: "verification_status", label: "Verification", type: "select", options: verificationOptions },
      ]}
      columns={[
        { key: "name", label: "Project" },
        { key: "developer_id", label: "Developer", render: (r) => String(devName[r.developer_id as string] ?? "—") },
        { key: "status", label: "Status", render: (r) => titleCase(String(r.status)) },
        { key: "expected_completion", label: "Expected" },
        { key: "verification_status", label: "Verification" },
      ]}
    />
  );
}

export function Areas({ me }: ViewProps) {
  return (
    <CrudView
      title="Areas"
      subtitle="Area profiles used for area intelligence pages and AI context"
      endpoint="/admin/areas"
      canWrite={me.perms.includes("data_sources:write")}
      fields={[
        { key: "name", label: "Name", required: true },
        { key: "slug", label: "Slug", required: true },
        { key: "description", label: "Description", type: "textarea" },
        { key: "latitude", label: "Latitude", type: "number" },
        { key: "longitude", label: "Longitude", type: "number" },
        { key: "image_url", label: "Image URL (licensed, https://)" },
        { key: "transport", label: "Transport (one per line)", type: "list" },
        { key: "amenities", label: "Amenities (one per line)", type: "list" },
        { key: "business_districts", label: "Business districts (one per line)", type: "list" },
        { key: "infrastructure", label: "Infrastructure developments (one per line)", type: "list" },
      ]}
      columns={[
        { key: "name", label: "Area" },
        { key: "slug", label: "Slug" },
        { key: "transport", label: "Transport", render: (r) => String((r.transport as string[]).length) },
      ]}
    />
  );
}

export function DataSources({ me }: ViewProps) {
  const canWrite = me.perms.includes("data_sources:write");
  const canImport = me.perms.includes("data:import");
  return (
    <>
      <CrudView
        title="Data sources"
        subtitle="Every figure shown to users references one of these. Confirm licence and redistribution rights before activating a source."
        endpoint="/admin/data-sources"
        canWrite={canWrite}
        fields={[
          { key: "name", label: "Name", required: true },
          { key: "kind", label: "Kind", type: "select", required: true,
            options: ["official", "licensed", "partner", "user", "demo"].map((v) => ({ value: v, label: titleCase(v) })) },
          { key: "url", label: "URL" },
          { key: "licence_notes", label: "Licence & permitted use", type: "textarea" },
          { key: "methodology", label: "Methodology", type: "textarea" },
          { key: "is_active", label: "Active", type: "checkbox" },
        ]}
        columns={[
          { key: "name", label: "Source" },
          { key: "kind", label: "Kind", render: (r) => <Badge value={String(r.kind)} /> },
          { key: "is_active", label: "Active", render: (r) => (r.is_active ? "Yes" : "No") },
          { key: "licence_notes", label: "Licence", render: (r) => <span className="line-clamp-2 text-xs text-muted">{String(r.licence_notes ?? "—")}</span> },
        ]}
      />
      {canImport && <MetricImport />}
    </>
  );
}

function MetricImport() {
  const sources = useApi<Rec[]>("/admin/data-sources");
  const [source, setSource] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Rec | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (dryRun: boolean) => {
    if (!file || !source) return toast("Choose a source and a CSV file", true);
    setBusy(true);
    const form = new FormData();
    form.append("file", file);
    await act(async () => {
      setResult(await api<Rec>(`/admin/import/area-metrics?source_id=${source}&dry_run=${dryRun}`, { method: "POST", body: form }));
    });
    setBusy(false);
  };

  return (
    <Card className="mt-8 space-y-4 p-5">
      <div>
        <h2 className="text-lg font-bold text-ink">Import area market data</h2>
        <p className="text-sm text-muted">CSV columns: <code>area_slug, metric, period (YYYY-MM-01), value</code>, optional <code>property_type, published_at</code>. Validate first; nothing is written unless every row is valid.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Data source">
          <select className={inputCls} value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">Select…</option>
            {(sources.data ?? []).map((s) => <option key={String(s.id)} value={String(s.id)}>{String(s.name)}</option>)}
          </select>
        </Field>
        <Field label="CSV file (max 2 MB)">
          <input className={`${inputCls} py-1.5`} type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
      </div>
      <div className="flex gap-2">
        <Button variant="outline" disabled={busy} onClick={() => run(true)}>Validate</Button>
        <Button disabled={busy || !result || Number(result.error_count) > 0 || Boolean(result.written)} onClick={() => run(false)}>Import</Button>
      </div>
      {result && (
        <div className="text-sm">
          <p><b>{String(result.valid_rows)}</b> valid rows · <b>{String(result.error_count)}</b> errors · <b>{String(result.written)}</b> written</p>
          {(result.errors as Rec[]).length > 0 && (
            <ul className="mt-2 max-h-48 list-disc overflow-y-auto pl-5 text-danger">
              {(result.errors as Rec[]).map((e, i) => <li key={i}>Row {String(e.row)}: {String(e.error)}</li>)}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}

export function Reports({ me }: ViewProps) {
  const list = useApi<Rec[]>("/admin/reports");
  const sources = useApi<Rec[]>("/admin/data-sources");
  const areas = useApi<Rec[]>("/admin/areas");
  const blank = { title: "", summary: "", body: "", area_id: "", period_start: "", period_end: "", geographic_coverage: "", methodology: "", source_id: "" };
  const [f, setF] = useState(blank);
  const set = (k: keyof typeof blank) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  if (!me.perms.includes("reports:write")) return <ErrorBox message="You don't have access to reports." />;
  return (
    <>
      <PageHeader title="Market reports" subtitle="Every published report must state its data period, source, coverage and methodology" />
      {list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : list.loading && !list.data ? <Loading /> : (
        <Table
          rows={list.data ?? []}
          columns={[
            { key: "title", label: "Title" },
            { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
            { key: "period_end", label: "Period end" },
            { key: "published_at", label: "Published", render: (r) => fmtDate(r.published_at) },
            { key: "actions", label: "", render: (r) => r.status !== "published" && (
              <Button size="sm" onClick={async () => (await act(() => api(`/admin/reports/${r.id}/publish`, { method: "POST" }), "Published")) && list.reload()}>Publish</Button>
            ) },
          ]}
        />
      )}
      <Card className="mt-8 space-y-4 p-5">
        <h2 className="text-lg font-bold text-ink">New report (draft)</h2>
        <Field label="Title"><input className={inputCls} value={f.title} onChange={set("title")} /></Field>
        <Field label="Summary"><textarea className={`${inputCls} h-20 py-2`} value={f.summary} onChange={set("summary")} /></Field>
        <Field label="Body (Markdown)"><textarea className={`${inputCls} h-48 py-2 font-mono`} value={f.body} onChange={set("body")} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Period start"><input type="date" className={inputCls} value={f.period_start} onChange={set("period_start")} /></Field>
          <Field label="Period end"><input type="date" className={inputCls} value={f.period_end} onChange={set("period_end")} /></Field>
          <Field label="Area (optional)">
            <select className={inputCls} value={f.area_id} onChange={set("area_id")}>
              <option value="">Dubai-wide</option>
              {(areas.data ?? []).map((a) => <option key={String(a.id)} value={String(a.id)}>{String(a.name)}</option>)}
            </select>
          </Field>
          <Field label="Data source">
            <select className={inputCls} value={f.source_id} onChange={set("source_id")}>
              <option value="">Select…</option>
              {(sources.data ?? []).map((s) => <option key={String(s.id)} value={String(s.id)}>{String(s.name)}</option>)}
            </select>
          </Field>
        </div>
        <Field label="Geographic coverage"><input className={inputCls} value={f.geographic_coverage} onChange={set("geographic_coverage")} /></Field>
        <Field label="Methodology"><textarea className={`${inputCls} h-24 py-2`} value={f.methodology} onChange={set("methodology")} /></Field>
        <Button
          onClick={async () => {
            const ok = await act(() => api("/admin/reports", { method: "POST", json: { ...f, area_id: f.area_id || null } }), "Draft created");
            if (ok) { setF(blank); list.reload(); }
          }}
        >
          Save draft
        </Button>
      </Card>
    </>
  );
}
