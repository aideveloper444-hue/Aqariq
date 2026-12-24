"""Role-based access control. Each admin role gets an explicit, least-privilege permission set."""

from enum import StrEnum

from app.models import Role


class Perm(StrEnum):
    users_read = "users:read"
    users_write = "users:write"
    properties_read = "properties:read"
    properties_write = "properties:write"
    properties_verify = "properties:verify"
    projects_write = "projects:write"
    developers_write = "developers:write"
    brokers_write = "brokers:write"
    partners_verify = "partners:verify"
    data_sources_write = "data_sources:write"
    data_import = "data:import"
    ai_config = "ai:config"
    ai_analytics = "ai:analytics"
    plans_write = "plans:write"
    payments_read = "payments:read"
    leads_read_all = "leads:read_all"
    reports_write = "reports:write"
    notifications_send = "notifications:send"
    support_manage = "support:manage"
    audit_read = "audit:read"
    roles_assign = "roles:assign"
    dashboard_read = "dashboard:read"
    # partner portal
    partner_inventory = "partner:inventory"
    partner_leads = "partner:leads"
    developer_projects = "developer:projects"


ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.user: frozenset(),
    Role.broker: frozenset({Perm.partner_inventory, Perm.partner_leads}),
    Role.developer: frozenset({Perm.partner_inventory, Perm.partner_leads, Perm.developer_projects}),
    Role.super_admin: frozenset(Perm),
    Role.operations_admin: frozenset(
        {
            Perm.dashboard_read, Perm.users_read, Perm.users_write, Perm.properties_read,
            Perm.properties_write, Perm.projects_write, Perm.developers_write, Perm.brokers_write,
            Perm.leads_read_all, Perm.notifications_send, Perm.support_manage, Perm.ai_analytics,
            Perm.audit_read,
        }
    ),
    Role.data_verification_manager: frozenset(
        {
            Perm.dashboard_read, Perm.properties_read, Perm.properties_write, Perm.properties_verify,
            Perm.projects_write, Perm.data_sources_write, Perm.data_import,
        }
    ),
    Role.partner_manager: frozenset(
        {
            Perm.dashboard_read, Perm.developers_write, Perm.brokers_write, Perm.partners_verify,
            Perm.leads_read_all, Perm.properties_read,
        }
    ),
    Role.customer_support: frozenset({Perm.dashboard_read, Perm.users_read, Perm.support_manage}),
    Role.content_editor: frozenset(
        {Perm.dashboard_read, Perm.reports_write, Perm.properties_read, Perm.ai_config}
    ),
    Role.finance_manager: frozenset({Perm.dashboard_read, Perm.payments_read, Perm.plans_write}),
}

ADMIN_ROLES = frozenset(
    {
        Role.super_admin, Role.operations_admin, Role.data_verification_manager, Role.partner_manager,
        Role.customer_support, Role.content_editor, Role.finance_manager,
    }
)


def has_perm(role: Role, perm: Perm) -> bool:
    return perm in ROLE_PERMISSIONS.get(role, frozenset())
