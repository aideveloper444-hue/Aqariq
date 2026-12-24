"use client";

import { useState } from "react";
import { api, fmtAED, fmtDate, titleCase } from "@/lib/api";
import { Badge, Button, Card, ErrorBox, Field, Loading, Modal, PageHeader, Stat, Table, act, inputCls, useApi } from "@/components/ui";
import type { ViewProps } from "./registry";

type Rec = Record<string, unknown>;

export function Overview({ me }: ViewProps) {
  const { data, error, loading, reload } = useApi<Rec>("/admin/overview");
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (loading || !data) return <Loading />;
  return (
    <>
      <PageHeader title={`Welcome, ${me.user.full_name.split(" ")[0]}`} subtitle="Platform health at a glance (last 30 days where noted)" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Investors" value={String(data.users_total)} hint={`${data.users_new_30d} new in 30 days`} />
        <Stat label="Active listings" value={String(data.properties_active)} />
        <Stat label="Pending verification" value={String(data.properties_pending)} />
        <Stat label="Leads (30d)" value={String(data.leads_30d)} />
        <Stat label="Active subscriptions" value={String(data.active_subscriptions)} />
        <Stat label="AI answers (30d)" value={String(data.ai_messages_30d)} />
        <Stat label="Open support tickets" value={String(data.open_tickets)} />
      </div>
      <Card className="mt-6 p-5">
        <h2 className="text-sm font-bold text-ink">Your permissions</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {(data.my_permissions as string[]).map((p) => <span key={p} className="rounded bg-alt px-2 py-1 text-xs text-muted">{p}</span>)}
        </div>
      </Card>
    </>
  );
}

const ROLES = ["user", "broker", "developer", "super_admin", "operations_admin", "data_verification_manager", "partner_manager", "customer_support", "content_editor", "finance_manager"];

export function Users({ me }: ViewProps) {
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const params = new URLSearchParams({ ...(q && { q }), ...(role && { role }) });
  const { data, error, loading, reload } = useApi<{ total: number; items: Rec[] }>(`/admin/users?${params}`, [q, role]);
  const [edit, setEdit] = useState<Rec | null>(null);
  const canWrite = me.perms.includes("users:write");
  const canAssign = me.perms.includes("roles:assign");
  return (
    <>
      <PageHeader title="Users" subtitle={data ? `${data.total} accounts` : undefined} />
      <div className="mb-4 flex flex-wrap gap-2">
        <input className={`${inputCls} max-w-xs`} placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className={`${inputCls} max-w-xs`} value={role} onChange={(e) => setRole(e.target.value)} aria-label="Filter by role">
          <option value="">All roles</option>
          {ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}
        </select>
      </div>
      {error ? <ErrorBox message={error} onRetry={reload} /> : loading && !data ? <Loading /> : (
        <Table
          rows={data?.items ?? []}
          onRow={canWrite ? (r) => setEdit({ ...r }) : undefined}
          columns={[
            { key: "full_name", label: "Name" },
            { key: "email", label: "Email" },
            { key: "role", label: "Role", render: (r) => titleCase(String(r.role)) },
            { key: "is_active", label: "Status", render: (r) => <Badge value={r.deletion_requested_at ? "deletion requested" : r.is_active ? "active" : "inactive"} /> },
            { key: "email_verified", label: "Verified", render: (r) => (r.email_verified ? "Yes" : "No") },
            { key: "last_login_at", label: "Last login", render: (r) => fmtDate(r.last_login_at) },
          ]}
        />
      )}
      <Modal
        title="Edit user"
        open={!!edit}
        onClose={() => setEdit(null)}
        footer={
          <>
            <Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button>
            <Button
              onClick={async () => {
                const body: Rec = { is_active: edit!.is_active };
                if (canAssign) body.role = edit!.role;
                if (canAssign && edit!.broker_id) body.broker_id = edit!.broker_id;
                if (canAssign && edit!.developer_id) body.developer_id = edit!.developer_id;
                if (await act(() => api(`/admin/users/${edit!.id}`, { method: "PATCH", json: body }), "User updated")) {
                  setEdit(null);
                  reload();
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
            <p className="text-sm text-muted">{String(edit.email)}</p>
            <Field label="Account active">
              <input type="checkbox" checked={Boolean(edit.is_active)} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />
            </Field>
            <Field label="Role" hint={canAssign ? "Changing role signs the user out of all sessions." : "Only a super admin can change roles."}>
              <select className={inputCls} disabled={!canAssign} value={String(edit.role)} onChange={(e) => setEdit({ ...edit, role: e.target.value })}>
                {ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}
              </select>
            </Field>
            {canAssign && edit.role === "broker" && <OrgPicker kind="brokers" value={edit.broker_id as string} onChange={(v) => setEdit({ ...edit, broker_id: v })} />}
            {canAssign && edit.role === "developer" && <OrgPicker kind="developers" value={edit.developer_id as string} onChange={(v) => setEdit({ ...edit, developer_id: v })} />}
          </>
        )}
      </Modal>
    </>
  );
}

function OrgPicker({ kind, value, onChange }: { kind: "brokers" | "developers"; value?: string; onChange: (v: string) => void }) {
  const { data } = useApi<Rec[]>(`/admin/${kind}`);
  return (
    <Field label={kind === "brokers" ? "Linked brokerage" : "Linked developer"} hint="Partners only see this organisation's inventory and leads.">
      <select className={inputCls} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">—</option>
        {(data ?? []).map((o) => <option key={String(o.id)} value={String(o.id)}>{String(o.company_name ?? o.name)} ({String(o.verification_status)})</option>)}
      </select>
    </Field>
  );
}

export function Verification({ me }: ViewProps) {
  const [status, setStatus] = useState("pending");
  const [q, setQ] = useState("");
  const params = new URLSearchParams({ ...(status && { status }), ...(q && { q }) });
  const { data, error, loading, reload } = useApi<{ total: number; items: Rec[] }>(`/admin/properties?${params}`, [status, q]);
  const [sel, setSel] = useState<Rec | null>(null);
  const [note, setNote] = useState("");
  const [rentVerified, setRentVerified] = useState(false);
  const canVerify = me.perms.includes("properties:verify");

  const decide = async (decision: string) => {
    const ok = await act(
      () => api(`/admin/properties/${sel!.id}/verify`, { method: "POST", json: { status: decision, note: note || null, rent_verified: rentVerified } }),
      `Listing marked ${decision}`,
    );
    if (ok) {
      setSel(null);
      setNote("");
      reload();
    }
  };

  return (
    <>
      <PageHeader title="Listing verification" subtitle="Review listings before they are shown as verified to investors" />
      <div className="mb-4 flex flex-wrap gap-2">
        {["pending", "verified", "unverified", "rejected", ""].map((s) => (
          <Button key={s || "all"} size="sm" variant={status === s ? "primary" : "outline"} onClick={() => setStatus(s)}>{s ? titleCase(s) : "All"}</Button>
        ))}
        <input className={`${inputCls} ml-auto max-w-xs`} placeholder="Search title" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {error ? <ErrorBox message={error} onRetry={reload} /> : loading && !data ? <Loading /> : (
        <Table
          rows={data?.items ?? []}
          empty="Nothing in this queue"
          onRow={canVerify ? (r) => { setSel(r); setRentVerified(false); } : undefined}
          columns={[
            { key: "title", label: "Listing" },
            { key: "area", label: "Area" },
            { key: "asking_price", label: "Price", render: (r) => fmtAED(r.asking_price) },
            { key: "source", label: "Source", render: (r) => <span>{String(r.source)} {r.source_kind === "demo" && <Badge value="demo" />}</span> },
            { key: "broker", label: "Partner", render: (r) => String(r.broker ?? r.developer ?? "—") },
            { key: "verification_status", label: "Status", render: (r) => <Badge value={String(r.verification_status)} /> },
            { key: "updated_at", label: "Updated", render: (r) => fmtDate(r.updated_at) },
          ]}
        />
      )}
      <Modal
        title="Verify listing"
        open={!!sel}
        onClose={() => setSel(null)}
        footer={
          <>
            <Button variant="danger" onClick={() => decide("rejected")}>Reject</Button>
            <Button variant="outline" onClick={() => decide("unverified")}>Mark unverified</Button>
            <Button onClick={() => decide("verified")}>Verify</Button>
          </>
        }
      >
        {sel && (
          <>
            <div>
              <div className="font-semibold text-ink">{String(sel.title)}</div>
              <div className="text-sm text-muted">{String(sel.area)} · {fmtAED(sel.asking_price)} · {String(sel.source)}</div>
            </div>
            <p className="text-sm text-muted">Verify only after checking the listing against the licensed source and its advertising permit. Verifying sends alerts to matching investors once.</p>
            <Field label="Rent figure independently verified">
              <input type="checkbox" checked={rentVerified} onChange={(e) => setRentVerified(e.target.checked)} />
            </Field>
            <Field label="Note (audit log)">
              <textarea className={`${inputCls} h-20 py-2`} value={note} onChange={(e) => setNote(e.target.value)} />
            </Field>
          </>
        )}
      </Modal>
    </>
  );
}

export function Leads() {
  const { data, error, loading, reload } = useApi<Rec[]>("/admin/leads");
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="Leads" subtitle="All consented enquiries routed to partners" />
      {loading && !data ? <Loading /> : (
        <Table
          rows={data ?? []}
          columns={[
            { key: "created_at", label: "Created", render: (r) => fmtDate(r.created_at) },
            { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
            { key: "broker_id", label: "Routed to", render: (r) => (r.broker_id ? "Broker" : "Developer") },
            { key: "first_response_at", label: "First response", render: (r) => fmtDate(r.first_response_at) },
            { key: "property_id", label: "Property", render: (r) => <code className="text-xs">{String(r.property_id ?? "—").slice(0, 8)}</code> },
          ]}
        />
      )}
    </>
  );
}

export function Support() {
  const [status, setStatus] = useState("open");
  const { data, error, loading, reload } = useApi<Rec[]>(`/admin/support/tickets${status ? `?status=${status}` : ""}`, [status]);
  const [sel, setSel] = useState<Rec | null>(null);
  const [resolution, setResolution] = useState("");
  const update = async (s: string) => {
    if (await act(() => api(`/admin/support/tickets/${sel!.id}`, { method: "PATCH", json: { status: s, resolution: resolution || null } }), "Ticket updated")) {
      setSel(null);
      reload();
    }
  };
  return (
    <>
      <PageHeader title="Customer support" subtitle="Help requests, data corrections, AI response reports and complaints" />
      <div className="mb-4 flex gap-2">
        {["open", "in_progress", "resolved", "closed", ""].map((s) => (
          <Button key={s || "all"} size="sm" variant={status === s ? "primary" : "outline"} onClick={() => setStatus(s)}>{s ? titleCase(s) : "All"}</Button>
        ))}
      </div>
      {error ? <ErrorBox message={error} onRetry={reload} /> : loading && !data ? <Loading /> : (
        <Table
          rows={data ?? []}
          onRow={(r) => { setSel(r); setResolution(String(r.resolution ?? "")); }}
          columns={[
            { key: "created_at", label: "Created", render: (r) => fmtDate(r.created_at) },
            { key: "category", label: "Category", render: (r) => titleCase(String(r.category)) },
            { key: "subject", label: "Subject" },
            { key: "status", label: "Status", render: (r) => <Badge value={String(r.status)} /> },
          ]}
        />
      )}
      <Modal
        title={String(sel?.subject ?? "")}
        open={!!sel}
        onClose={() => setSel(null)}
        footer={
          <>
            <Button variant="outline" onClick={() => update("in_progress")}>In progress</Button>
            <Button onClick={() => update("resolved")}>Resolve & notify user</Button>
          </>
        }
      >
        {sel && (
          <>
            <div className="flex gap-2"><Badge value={String(sel.category)} /><Badge value={String(sel.status)} /></div>
            <p className="whitespace-pre-wrap text-sm text-ink">{String(sel.body)}</p>
            {!!sel.related_type && <p className="text-xs text-muted">Related {String(sel.related_type)}: <code>{String(sel.related_id)}</code></p>}
            <Field label="Resolution (visible to the user)">
              <textarea className={`${inputCls} h-24 py-2`} value={resolution} onChange={(e) => setResolution(e.target.value)} />
            </Field>
          </>
        )}
      </Modal>
    </>
  );
}

export function AuditLogs() {
  const [entity, setEntity] = useState("");
  const { data, error, loading, reload } = useApi<Rec[]>(`/admin/audit-logs${entity ? `?entity_type=${entity}` : ""}`, [entity]);
  return (
    <>
      <PageHeader title="Audit logs" subtitle="Immutable record of security-relevant and administrative actions" />
      <select className={`${inputCls} mb-4 max-w-xs`} value={entity} onChange={(e) => setEntity(e.target.value)} aria-label="Entity type">
        <option value="">All entities</option>
        {["user", "property", "lead", "plan", "setting", "subscription", "ticket", "report", "data_source", "developer", "broker", "project"].map((e) => <option key={e} value={e}>{titleCase(e)}</option>)}
      </select>
      {error ? <ErrorBox message={error} onRetry={reload} /> : loading && !data ? <Loading /> : (
        <Table
          rows={data ?? []}
          columns={[
            { key: "created_at", label: "Time", render: (r) => fmtDate(r.created_at) },
            { key: "action", label: "Action", render: (r) => <code className="text-xs">{String(r.action)}</code> },
            { key: "entity_type", label: "Entity", render: (r) => `${r.entity_type}${r.entity_id ? ` · ${String(r.entity_id).slice(0, 8)}` : ""}` },
            { key: "actor_id", label: "Actor", render: (r) => <code className="text-xs">{String(r.actor_id ?? "system").slice(0, 8)}</code> },
            { key: "ip_address", label: "IP" },
            { key: "details", label: "Details", render: (r) => <code className="text-xs text-muted">{JSON.stringify(r.details).slice(0, 80)}</code> },
          ]}
        />
      )}
    </>
  );
}

export function Notifications() {
  const [form, setForm] = useState({ title: "", body: "", kind: "system", campaign_key: "" });
  return (
    <>
      <PageHeader title="Notifications" subtitle="Broadcast to investors who have not opted out of the selected category" />
      <Card className="max-w-2xl space-y-4 p-5">
        <Field label="Category">
          <select className={inputCls} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
            <option value="system">Product & service updates</option>
            <option value="area_report">Area market reports</option>
            <option value="rental_market">Rental market changes</option>
          </select>
        </Field>
        <Field label="Campaign key" hint="Lowercase, unique per campaign. Re-sending the same key never duplicates notifications.">
          <input className={inputCls} value={form.campaign_key} onChange={(e) => setForm({ ...form, campaign_key: e.target.value.toLowerCase() })} />
        </Field>
        <Field label="Title"><input className={inputCls} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
        <Field label="Message"><textarea className={`${inputCls} h-28 py-2`} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} /></Field>
        <Button
          onClick={async () => {
            if (!confirm("Send this notification to all opted-in investors?")) return;
            const ok = await act(() => api("/admin/notifications/broadcast", { method: "POST", json: form }), "Broadcast queued");
            if (ok) setForm({ title: "", body: "", kind: "system", campaign_key: "" });
          }}
        >
          Send broadcast
        </Button>
      </Card>
    </>
  );
}
