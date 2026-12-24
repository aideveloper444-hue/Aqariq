import type { ComponentType } from "react";
import { AIAnalytics, AIConfig, DeveloperProjects, PartnerAnalytics, PartnerInventory, PartnerLeads, Payments, Plans } from "./business";
import { Areas, Brokers, DataSources, Developers, Projects, Reports } from "./data";
import { AuditLogs, Leads, Notifications, Overview, Support, Users, Verification } from "./ops";

export type Me = { user: { id: string; full_name: string; email: string; role: string }; perms: string[] };
export type ViewProps = { me: Me };

type View = { id: string; label: string; section: string; perms: string[]; component: ComponentType<ViewProps> };

// A view is shown when the signed-in user holds ANY of its permissions. The backend enforces the same
// permissions on every endpoint; hiding views is only a convenience.
export const VIEWS: View[] = [
  { id: "overview", label: "Overview", section: "Operations", perms: ["dashboard:read"], component: Overview },
  { id: "users", label: "Users", section: "Operations", perms: ["users:read"], component: Users },
  { id: "verification", label: "Listing verification", section: "Operations", perms: ["properties:read", "properties:verify"], component: Verification },
  { id: "leads", label: "Leads", section: "Operations", perms: ["leads:read_all"], component: Leads },
  { id: "support", label: "Customer support", section: "Operations", perms: ["support:manage"], component: Support },
  { id: "notifications", label: "Notifications", section: "Operations", perms: ["notifications:send"], component: Notifications },

  { id: "projects", label: "Projects", section: "Data", perms: ["projects:write", "dashboard:read"], component: Projects },
  { id: "developers", label: "Developers", section: "Data", perms: ["developers:write", "partners:verify"], component: Developers },
  { id: "brokers", label: "Brokers", section: "Data", perms: ["brokers:write", "partners:verify"], component: Brokers },
  { id: "areas", label: "Areas", section: "Data", perms: ["data_sources:write"], component: Areas },
  { id: "data-sources", label: "Data sources & import", section: "Data", perms: ["data_sources:write", "data:import"], component: DataSources },
  { id: "reports", label: "Market reports", section: "Data", perms: ["reports:write"], component: Reports },

  { id: "ai-config", label: "AI configuration", section: "AI", perms: ["ai:config"], component: AIConfig },
  { id: "ai-analytics", label: "AI performance", section: "AI", perms: ["ai:analytics"], component: AIAnalytics },

  { id: "plans", label: "Subscription plans", section: "Finance", perms: ["plans:write"], component: Plans },
  { id: "payments", label: "Payments", section: "Finance", perms: ["payments:read"], component: Payments },

  { id: "audit", label: "Audit logs", section: "Security", perms: ["audit:read"], component: AuditLogs },

  { id: "inventory", label: "Inventory", section: "Partner portal", perms: ["partner:inventory"], component: PartnerInventory },
  { id: "partner-leads", label: "My leads", section: "Partner portal", perms: ["partner:leads"], component: PartnerLeads },
  { id: "partner-analytics", label: "Analytics", section: "Partner portal", perms: ["partner:inventory"], component: PartnerAnalytics },
  { id: "dev-projects", label: "Projects & announcements", section: "Partner portal", perms: ["developer:projects"], component: DeveloperProjects },
];
