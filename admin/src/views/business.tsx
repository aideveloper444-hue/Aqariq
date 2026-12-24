"use client";

import { useState } from "react";
import { api, fmtAED, fmtDate, titleCase } from "@/lib/api";
import { Badge, Button, Card, ErrorBox, Field, Loading, Modal, PageHeader, Stat, Table, act, inputCls, useApi } from "@/components/ui";
import type { ViewProps } from "./registry";

type Rec = Record<string, unknown>;

export function AIConfig() {
  const cfg = useApi<Rec>("/admin/ai/config");
  const [form, setForm] = useState<Rec | null>(null);
  const v = form ?? cfg.data;
  if (cfg.error) return <ErrorBox message={cfg.error} onRetry={cfg.reload} />;
  if (!v) return <Loading />;
  return (
    <>
      <PageHeader title="AI configuration" subtitle="Model and behaviour of the AI analyst. Grounding rules in the system prompt cannot be overridden here." />
      <Card className="max-w-2xl space-y-4 p-5">
        <Field label="AI assistant enabled">
          <input type="checkbox" checked={Boolean(v.enabled)} onChange={(e) => setForm({ ...v, enabled: e.target.checked })} />
        </Field>
        <Field label="Model" hint="Default: claude-opus-5-5">
          <input className={inputCls} value={String(v.model)} onChange={(e) => setForm({ ...v, model: e.target.value })} />
        </Field>
        <Field label="Effort" hint="Higher effort = deeper analysis, more tokens and latency.">
          <select className={inputCls} value={String(v.effort)} onChange={(e) => setForm({ ...v, effort: e.target.value })}>
            {["low", "medium", "high", "xhigh", "max"].map((x) => <option key={x}>{x}</option>)}
          </select>
        </Field>
        <Field label="Additional operator guidance" hint="Appended to the system prompt (max 2,000 characters). Use for tone or topical emphasis.">
          <textarea className={`${inputCls} h-32 py-2`} maxLength={2000} value={String(v.extra_instructions ?? "")} onChange={(e) => setForm({ ...v, extra_instructions: e.target.value })} />
        </Field>
        <Button
          disabled={!form}
          onClick={async () => {
            if (await act(() => api("/admin/ai/config", { method: "PUT", json: v }), "AI configuration saved")) {
              setForm(null);
              cfg.reload();
            }
          }}
        >
          Save
        </Button>
      </Card>
    </>
  );
}

export function AIAnalytics() {
  const [days, setDays] = useState(30);
  const a = useApi<Rec>(`/admin/ai/analytics?days=${days}`, [days]);
  const flagged = useApi<Rec[]>("/admin/ai/flagged");
  const d = a.data;
  return (
    <>
      <PageHeader
        title="AI performance"
        subtitle="Grounding, reliability and user feedback for the AI analyst"
        actions={
          <select className={inputCls} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period">
            {[7, 30, 90].map((n) => <option key={n} value={n}>Last {n} days</option>)}
          </select>
        }
      />
      {a.error ? <ErrorBox message={a.error} onRetry={a.reload} /> : !d ? <Loading /> : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Answers" value={String(d.answers)} hint={`${d.sessions} sessions`} />
          <Stat label="Answers with sources" value={d.answers_with_sources_pct == null ? "—" : `${d.answers_with_sources_pct}%`} />
          <Stat label="Avg. latency" value={d.avg_latency_ms == null ? "—" : `${(Number(d.avg_latency_ms) / 1000).toFixed(1)}s`} />
          <Stat label="Feedback" value={`👍 ${(d.feedback as Rec).positive} · 👎 ${(d.feedback as Rec).negative}`} />
          <Stat label="Input tokens" value={Number((d.tokens as Rec).input).toLocaleString()} />
          <Stat label="Output tokens" value={Number((d.tokens as Rec).output).toLocaleString()} />
          <Card className="col-span-2 p-4">
            <div className="text-xs font-semibold text-muted">Status breakdown</div>
            <div className="mt-2 flex flex-wrap gap-2">
              {Object.entries(d.by_status as Rec).map(([k, v]) => <span key={k} className="text-sm"><Badge value={k} /> {String(v)}</span>)}
            </div>
            <div className="mt-3 text-xs font-semibold text-muted">Tool usage</div>
            <div className="mt-1 text-sm text-ink">{Object.entries(d.tool_usage as Rec).map(([k, v]) => `${k}: ${v}`).join(" · ") || "—"}</div>
          </Card>
        </div>
      )}
      <h2 className="mb-3 mt-8 text-lg font-bold text-ink">Flagged answers</h2>
      {flagged.loading && !flagged.data ? <Loading /> : (
        <Table
          rows={flagged.data ?? []}
          empty="No flagged answers"
          columns={[
            { key: "created_at", label: "Time", render: (r) => fmtDate(r.created_at) },
            { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
            { key: "feedback", label: "Feedback", render: (r) => (r.feedback === -1 ? "👎" : "—") },
            { key: "sources", label: "Sources" },
            { key: "content", label: "Answer", render: (r) => <span className="line-clamp-3 text-xs">{String(r.content)}</span> },
          ]}
        />
      )}
    </>
  );
}

export function Plans({ me }: ViewProps) {
  const p = useApi<Rec[]>("/admin/plans");
  const [edit, setEdit] = useState<Rec | null>(null);
  const canWrite = me.perms.includes("plans:write");
  return (
    <>
      <PageHeader title="Subscription plans" subtitle="Prices and entitlements are enforced by the backend; changes apply to new checkouts immediately" />
      {p.error ? <ErrorBox message={p.error} onRetry={p.reload} /> : !p.data ? <Loading /> : (
        <div className="grid gap-4 md:grid-cols-3">
          {p.data.map((plan) => (
            <Card key={String(plan.code)} className="p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-ink">{String(plan.name)}</h2>
                <Badge value={plan.is_active ? "active" : "inactive"} />
              </div>
              <div className="mt-2 text-2xl font-bold text-ink">{String(plan.currency)} {Number(plan.price_monthly).toFixed(2)}<span className="text-sm font-normal text-muted"> / month</span></div>
              <dl className="mt-4 space-y-1 text-sm">
                {Object.entries(plan.limits as Rec).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2"><dt className="text-muted">{titleCase(k)}</dt><dd className="font-semibold text-ink">{String(v)}</dd></div>
                ))}
              </dl>
              {canWrite && <Button className="mt-4 w-full" variant="outline" onClick={() => setEdit({ ...plan, limits_json: JSON.stringify(plan.limits, null, 2), features_text: (plan.features as string[]).join("\n") })}>Edit</Button>}
            </Card>
          ))}
        </div>
      )}
      <Modal
        title={`Edit ${String(edit?.name ?? "")} plan`}
        open={!!edit}
        onClose={() => setEdit(null)}
        footer={
          <>
            <Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button>
            <Button
              onClick={async () => {
                let limits: Rec;
                try { limits = JSON.parse(String(edit!.limits_json)); } catch { return alert("Limits must be valid JSON"); }
                const body = {
                  name: edit!.name, price_monthly: Number(edit!.price_monthly), currency: edit!.currency,
                  features: String(edit!.features_text).split("\n").map((s) => s.trim()).filter(Boolean),
                  limits, is_active: edit!.is_active, sort_order: edit!.sort_order,
                };
                if (await act(() => api(`/admin/plans/${edit!.code}`, { method: "PUT", json: body }), "Plan updated")) {
                  setEdit(null);
                  p.reload();
                }
              }}
            >
              Save
            </Button>
          </>
        }
      >
        {edit && (
          <>
            <Field label="Name"><input className={inputCls} value={String(edit.name)} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label="Monthly price"><input type="number" min={0} step="0.01" className={inputCls} value={String(edit.price_monthly)} onChange={(e) => setEdit({ ...edit, price_monthly: e.target.value })} /></Field>
            <Field label="Features (one per line)"><textarea className={`${inputCls} h-28 py-2`} value={String(edit.features_text)} onChange={(e) => setEdit({ ...edit, features_text: e.target.value })} /></Field>
            <Field label="Entitlement limits (JSON)" hint="Keys: ai_questions_per_day, max_compare, max_portfolios, max_holdings, max_watchlist, advanced_analysis, advanced_calculator, reports, market_intelligence_advanced">
              <textarea className={`${inputCls} h-40 py-2 font-mono text-xs`} value={String(edit.limits_json)} onChange={(e) => setEdit({ ...edit, limits_json: e.target.value })} />
            </Field>
            <Field label="Active"><input type="checkbox" checked={Boolean(edit.is_active)} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} /></Field>
          </>
        )}
      </Modal>
    </>
  );
}

export function Payments() {
  const p = useApi<Rec>("/admin/payments");
  if (p.error) return <ErrorBox message={p.error} onRetry={p.reload} />;
  if (!p.data) return <Loading />;
  return (
    <>
      <PageHeader title="Payments & invoices" />
      <div className="mb-6 max-w-xs"><Stat label="Total successful revenue" value={fmtAED(p.data.total_revenue)} /></div>
      <Table
        rows={p.data.items as Rec[]}
        columns={[
          { key: "created_at", label: "Date", render: (r) => fmtDate(r.created_at) },
          { key: "receipt_number", label: "Receipt" },
          { key: "amount", label: "Amount", render: (r) => `${r.currency} ${Number(r.amount).toFixed(2)}` },
          { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
          { key: "provider", label: "Provider" },
          { key: "user_id", label: "User", render: (r) => <code className="text-xs">{String(r.user_id).slice(0, 8)}</code> },
        ]}
      />
    </>
  );
}

// ---------------------------------------------------------------- partner portal
export function PartnerInventory() {
  const inv = useApi<Rec[]>("/partner/inventory");
  const areas = useApi<Rec[]>("/areas");
  const blank = { title: "", area_id: "", property_type: "apartment", bedrooms: "1", bathrooms: "1", size_sqft: "", asking_price: "", completion_status: "ready", annual_rent: "", service_charge_per_sqft: "", permit_number: "", description: "" };
  const [f, setF] = useState<typeof blank | null>(null);
  return (
    <>
      <PageHeader title="Property inventory" subtitle="New and edited listings require Aqariq verification before they show as verified" actions={<Button onClick={() => setF(blank)}>Submit listing</Button>} />
      {inv.error ? <ErrorBox message={inv.error} onRetry={inv.reload} /> : !inv.data ? <Loading /> : (
        <Table
          rows={inv.data}
          empty="No listings yet"
          columns={[
            { key: "title", label: "Listing" },
            { key: "asking_price", label: "Price", render: (r) => fmtAED(r.asking_price) },
            { key: "verification_status", label: "Verification", render: (r) => <Badge value={String(r.verification_status)} /> },
            { key: "is_active", label: "Active", render: (r) => (r.is_active ? "Yes" : "No") },
            { key: "updated_at", label: "Updated", render: (r) => fmtDate(r.updated_at) },
            { key: "x", label: "", render: (r) => !r.is_active ? null : (
              <Button size="sm" variant="ghost" onClick={async () => (await act(() => api(`/partner/inventory/${r.id}/deactivate`, { method: "POST" }), "Listing deactivated")) && inv.reload()}>Deactivate</Button>
            ) },
          ]}
        />
      )}
      <Modal
        title="Submit listing"
        open={!!f}
        onClose={() => setF(null)}
        footer={
          <>
            <Button variant="outline" onClick={() => setF(null)}>Cancel</Button>
            <Button
              onClick={async () => {
                const n = (v: string) => (v === "" ? null : Number(v));
                const body = { ...f!, bedrooms: Number(f!.bedrooms), bathrooms: Number(f!.bathrooms), size_sqft: Number(f!.size_sqft),
                  asking_price: Number(f!.asking_price), annual_rent: n(f!.annual_rent), service_charge_per_sqft: n(f!.service_charge_per_sqft),
                  permit_number: f!.permit_number || null, description: f!.description || null };
                if (await act(() => api("/partner/inventory", { method: "POST", json: body }), "Submitted for verification")) {
                  setF(null);
                  inv.reload();
                }
              }}
            >
              Submit
            </Button>
          </>
        }
      >
        {f && (
          <>
            <Field label="Title"><input className={inputCls} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Area">
                <select className={inputCls} value={f.area_id} onChange={(e) => setF({ ...f, area_id: e.target.value })}>
                  <option value="">Select…</option>
                  {(areas.data ?? []).map((a) => <option key={String(a.id)} value={String(a.id)}>{String(a.name)}</option>)}
                </select>
              </Field>
              <Field label="Type">
                <select className={inputCls} value={f.property_type} onChange={(e) => setF({ ...f, property_type: e.target.value })}>
                  {["apartment", "villa", "townhouse", "penthouse", "office", "retail", "land"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
                </select>
              </Field>
              <Field label="Bedrooms"><input type="number" min={0} className={inputCls} value={f.bedrooms} onChange={(e) => setF({ ...f, bedrooms: e.target.value })} /></Field>
              <Field label="Bathrooms"><input type="number" min={0} className={inputCls} value={f.bathrooms} onChange={(e) => setF({ ...f, bathrooms: e.target.value })} /></Field>
              <Field label="Size (sq ft)"><input type="number" min={1} className={inputCls} value={f.size_sqft} onChange={(e) => setF({ ...f, size_sqft: e.target.value })} /></Field>
              <Field label="Asking price (AED)"><input type="number" min={1} className={inputCls} value={f.asking_price} onChange={(e) => setF({ ...f, asking_price: e.target.value })} /></Field>
              <Field label="Completion">
                <select className={inputCls} value={f.completion_status} onChange={(e) => setF({ ...f, completion_status: e.target.value })}>
                  <option value="ready">Ready</option><option value="off_plan">Off-plan</option>
                </select>
              </Field>
              <Field label="Annual rent (AED, optional)"><input type="number" min={0} className={inputCls} value={f.annual_rent} onChange={(e) => setF({ ...f, annual_rent: e.target.value })} /></Field>
              <Field label="Service charge / sq ft"><input type="number" min={0} className={inputCls} value={f.service_charge_per_sqft} onChange={(e) => setF({ ...f, service_charge_per_sqft: e.target.value })} /></Field>
              <Field label="Advertising permit no."><input className={inputCls} value={f.permit_number} onChange={(e) => setF({ ...f, permit_number: e.target.value })} /></Field>
            </div>
            <Field label="Description"><textarea className={`${inputCls} h-24 py-2`} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          </>
        )}
      </Modal>
    </>
  );
}

export function PartnerLeads() {
  const [status, setStatus] = useState("");
  const leads = useApi<Rec[]>(`/partner/leads${status ? `?status=${status}` : ""}`, [status]);
  const [sel, setSel] = useState<Rec | null>(null);
  return (
    <>
      <PageHeader title="Leads" subtitle="Investors who consented to share their details with your organisation" />
      <div className="mb-4 flex flex-wrap gap-2">
        {["", "new", "contacted", "qualified", "closed", "rejected"].map((s) => (
          <Button key={s || "all"} size="sm" variant={status === s ? "primary" : "outline"} onClick={() => setStatus(s)}>{s ? titleCase(s) : "All"}</Button>
        ))}
      </div>
      {leads.error ? <ErrorBox message={leads.error} onRetry={leads.reload} /> : !leads.data ? <Loading /> : (
        <Table
          rows={leads.data}
          empty="No leads"
          onRow={(r) => setSel({ ...r })}
          columns={[
            { key: "created_at", label: "Received", render: (r) => fmtDate(r.created_at) },
            { key: "contact", label: "Investor", render: (r) => String((r.contact as Rec | null)?.name ?? "Account closed") },
            { key: "property", label: "Property", render: (r) => String((r.property as Rec | null)?.title ?? "—") },
            { key: "contact_preference", label: "Prefers", render: (r) => titleCase(String(r.contact_preference)) },
            { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
          ]}
        />
      )}
      <Modal
        title="Lead"
        open={!!sel}
        onClose={() => setSel(null)}
        footer={<Button onClick={async () => {
          if (await act(() => api(`/partner/leads/${sel!.id}`, { method: "PATCH", json: { status: sel!.status, partner_notes: sel!.partner_notes ?? null } }), "Lead updated")) {
            setSel(null);
            leads.reload();
          }
        }}>Save</Button>}
      >
        {sel && (
          <>
            {sel.contact ? (
              <Card className="p-4 text-sm">
                <div className="font-semibold text-ink">{String((sel.contact as Rec).name)}</div>
                <div className="text-muted">{String((sel.contact as Rec).email)}</div>
                {!!(sel.contact as Rec).phone && <div className="text-muted">{String((sel.contact as Rec).phone)}</div>}
              </Card>
            ) : <p className="text-sm text-muted">The investor has closed their account; contact details are no longer available.</p>}
            {!!sel.message && <p className="whitespace-pre-wrap text-sm text-ink">“{String(sel.message)}”</p>}
            <Field label="Status">
              <select className={inputCls} value={String(sel.status)} onChange={(e) => setSel({ ...sel, status: e.target.value })}>
                {["new", "contacted", "qualified", "closed", "rejected"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
              </select>
            </Field>
            <Field label="Internal notes"><textarea className={`${inputCls} h-24 py-2`} value={String(sel.partner_notes ?? "")} onChange={(e) => setSel({ ...sel, partner_notes: e.target.value })} /></Field>
          </>
        )}
      </Modal>
    </>
  );
}

export function PartnerAnalytics() {
  const a = useApi<Rec>("/partner/analytics");
  if (a.error) return <ErrorBox message={a.error} onRetry={a.reload} />;
  if (!a.data) return <Loading />;
  const d = a.data;
  return (
    <>
      <PageHeader title="Analytics" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Total leads" value={String(d.total_leads)} />
        <Stat label="Avg. first response" value={d.avg_first_response_hours == null ? "—" : `${d.avg_first_response_hours} h`} />
        <Stat label="Property saves" value={String(d.property_saves)} />
        <Stat label="Verified listings" value={String((d.inventory_by_verification as Rec).verified ?? 0)} />
      </div>
      <Card className="mt-6 p-5">
        <h2 className="text-sm font-bold text-ink">Leads by status</h2>
        <div className="mt-3 flex flex-wrap gap-4 text-sm">
          {Object.entries(d.leads_by_status as Rec).map(([k, v]) => <span key={k}><Badge value={k} /> {String(v)}</span>)}
        </div>
      </Card>
    </>
  );
}

export function DeveloperProjects() {
  const projects = useApi<Rec[]>("/partner/projects");
  const areas = useApi<Rec[]>("/areas");
  const [p, setP] = useState({ name: "", slug: "", area_id: "", status: "announced", expected_completion: "", description: "" });
  const [ann, setAnn] = useState({ title: "", body: "", project_id: "" });
  return (
    <>
      <PageHeader title="Projects & announcements" />
      {projects.error ? <ErrorBox message={projects.error} onRetry={projects.reload} /> : !projects.data ? <Loading /> : (
        <Table rows={projects.data} empty="No projects yet" columns={[
          { key: "name", label: "Project" },
          { key: "status", label: "Status", render: (r) => titleCase(String(r.status)) },
          { key: "expected_completion", label: "Expected completion" },
          { key: "verification_status", label: "Verification", render: (r) => <Badge value={String(r.verification_status)} /> },
        ]} />
      )}
      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <Card className="space-y-3 p-5">
          <h2 className="text-lg font-bold text-ink">Submit a project</h2>
          <Field label="Name"><input className={inputCls} value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></Field>
          <Field label="Slug"><input className={inputCls} value={p.slug} onChange={(e) => setP({ ...p, slug: e.target.value.toLowerCase() })} /></Field>
          <Field label="Area">
            <select className={inputCls} value={p.area_id} onChange={(e) => setP({ ...p, area_id: e.target.value })}>
              <option value="">Select…</option>
              {(areas.data ?? []).map((a) => <option key={String(a.id)} value={String(a.id)}>{String(a.name)}</option>)}
            </select>
          </Field>
          <Field label="Status">
            <select className={inputCls} value={p.status} onChange={(e) => setP({ ...p, status: e.target.value })}>
              {["announced", "under_construction", "completed", "on_hold"].map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
            </select>
          </Field>
          <Field label="Expected completion"><input type="date" className={inputCls} value={p.expected_completion} onChange={(e) => setP({ ...p, expected_completion: e.target.value })} /></Field>
          <Field label="Description"><textarea className={`${inputCls} h-20 py-2`} value={p.description} onChange={(e) => setP({ ...p, description: e.target.value })} /></Field>
          <Button onClick={async () => {
            if (await act(() => api("/partner/projects", { method: "POST", json: { ...p, expected_completion: p.expected_completion || null, description: p.description || null } }), "Project submitted for verification")) {
              setP({ name: "", slug: "", area_id: "", status: "announced", expected_completion: "", description: "" });
              projects.reload();
            }
          }}>Submit</Button>
        </Card>
        <Card className="space-y-3 p-5">
          <h2 className="text-lg font-bold text-ink">Send an announcement</h2>
          <p className="text-sm text-muted">Delivered to investors watching your company or the selected project. Verified developers only.</p>
          <Field label="Project (optional)">
            <select className={inputCls} value={ann.project_id} onChange={(e) => setAnn({ ...ann, project_id: e.target.value })}>
              <option value="">Company-wide</option>
              {(projects.data ?? []).map((x) => <option key={String(x.id)} value={String(x.id)}>{String(x.name)}</option>)}
            </select>
          </Field>
          <Field label="Title"><input className={inputCls} value={ann.title} onChange={(e) => setAnn({ ...ann, title: e.target.value })} /></Field>
          <Field label="Message"><textarea className={`${inputCls} h-24 py-2`} maxLength={1000} value={ann.body} onChange={(e) => setAnn({ ...ann, body: e.target.value })} /></Field>
          <Button onClick={async () => {
            let sent = 0;
            const ok = await act(async () => {
              sent = (await api<{ recipients: number }>("/partner/announcements", { method: "POST", json: { ...ann, project_id: ann.project_id || null } })).recipients;
            });
            if (ok) {
              alert(`Announcement sent to ${sent} investor(s).`);
              setAnn({ title: "", body: "", project_id: "" });
            }
          }}>Send</Button>
        </Card>
      </div>
    </>
  );
}
