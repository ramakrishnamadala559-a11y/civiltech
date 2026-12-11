"""Server-side RBAC, permission matrix, and department/jurisdiction authorization."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    CITIZEN = "CITIZEN"
    GOVERNMENT_OFFICIAL = "GOVERNMENT_OFFICIAL"
    SECRETARIAT_OFFICER = "SECRETARIAT_OFFICER"
    DEPARTMENT_OFFICER = "DEPARTMENT_OFFICER"
    DEPARTMENT_HEAD = "DEPARTMENT_HEAD"
    DISTRICT_COLLECTOR = "DISTRICT_COLLECTOR"
    STATE_ADMIN = "STATE_ADMIN"
    STATE_NODAL_OFFICER = "STATE_NODAL_OFFICER"
    AUDITOR = "AUDITOR"
    SUPER_ADMIN = "SUPER_ADMIN"


ADMIN_MFA_REQUIRED_ROLES: set[UserRole] = {
    UserRole.DEPARTMENT_HEAD,
    UserRole.DISTRICT_COLLECTOR,
    UserRole.STATE_ADMIN,
    UserRole.STATE_NODAL_OFFICER,
    UserRole.AUDITOR,
    UserRole.SUPER_ADMIN,
}

OFFICIAL_ROLES: set[UserRole] = {
    UserRole.GOVERNMENT_OFFICIAL,
    UserRole.SECRETARIAT_OFFICER,
    UserRole.DEPARTMENT_OFFICER,
    UserRole.DEPARTMENT_HEAD,
    UserRole.DISTRICT_COLLECTOR,
    UserRole.STATE_ADMIN,
    UserRole.STATE_NODAL_OFFICER,
    UserRole.AUDITOR,
    UserRole.SUPER_ADMIN,
}


class GovernmentLevel(StrEnum):
    CITIZEN = "CITIZEN"
    WARD_SECRETARIAT = "WARD_SECRETARIAT"
    MANDAL_ULB = "MANDAL_ULB"
    DISTRICT = "DISTRICT"
    STATE = "STATE"
    PLATFORM_ADMIN = "PLATFORM_ADMIN"


ROLE_GOVT_LEVEL: dict[UserRole, GovernmentLevel] = {
    UserRole.CITIZEN: GovernmentLevel.CITIZEN,
    UserRole.GOVERNMENT_OFFICIAL: GovernmentLevel.MANDAL_ULB,
    UserRole.SECRETARIAT_OFFICER: GovernmentLevel.WARD_SECRETARIAT,
    UserRole.DEPARTMENT_OFFICER: GovernmentLevel.MANDAL_ULB,
    UserRole.DEPARTMENT_HEAD: GovernmentLevel.DISTRICT,
    UserRole.DISTRICT_COLLECTOR: GovernmentLevel.DISTRICT,
    UserRole.STATE_ADMIN: GovernmentLevel.STATE,
    UserRole.STATE_NODAL_OFFICER: GovernmentLevel.STATE,
    UserRole.AUDITOR: GovernmentLevel.STATE,
    UserRole.SUPER_ADMIN: GovernmentLevel.PLATFORM_ADMIN,
}

GOVT_LEVEL_RANK: dict[GovernmentLevel, int] = {
    GovernmentLevel.CITIZEN: 0,
    GovernmentLevel.WARD_SECRETARIAT: 1,
    GovernmentLevel.MANDAL_ULB: 2,
    GovernmentLevel.DISTRICT: 3,
    GovernmentLevel.STATE: 4,
    GovernmentLevel.PLATFORM_ADMIN: 5,
}

ROLE_MANAGEABLE_SUBORDINATE_ROLES: dict[UserRole, set[UserRole]] = {
    UserRole.SUPER_ADMIN: set(UserRole),
    UserRole.STATE_ADMIN: {
        UserRole.GOVERNMENT_OFFICIAL,
        UserRole.SECRETARIAT_OFFICER,
        UserRole.DEPARTMENT_OFFICER,
        UserRole.DEPARTMENT_HEAD,
        UserRole.DISTRICT_COLLECTOR,
        UserRole.AUDITOR,
    },
    UserRole.STATE_NODAL_OFFICER: {
        UserRole.GOVERNMENT_OFFICIAL,
        UserRole.SECRETARIAT_OFFICER,
        UserRole.DEPARTMENT_OFFICER,
        UserRole.DEPARTMENT_HEAD,
        UserRole.DISTRICT_COLLECTOR,
    },
    UserRole.DISTRICT_COLLECTOR: {
        UserRole.GOVERNMENT_OFFICIAL,
        UserRole.SECRETARIAT_OFFICER,
        UserRole.DEPARTMENT_OFFICER,
        UserRole.DEPARTMENT_HEAD,
    },
}


class Permission(StrEnum):
    COMPLAINT_CREATE = "complaint:create"
    COMPLAINT_READ_OWN = "complaint:read_own"
    COMPLAINT_READ_SCOPED = "complaint:read_scoped"
    COMPLAINT_ASSIGN = "complaint:assign"
    COMPLAINT_REASSIGN = "complaint:reassign"
    COMPLAINT_UPDATE_STATUS = "complaint:update_status"
    COMPLAINT_ESCALATE = "complaint:escalate"
    COMPLAINT_RESOLVE = "complaint:resolve"
    COMPLAINT_APPEAL = "complaint:appeal"
    COMPLAINT_REVIEW_APPEAL = "complaint:review_appeal"
    COMPLAINT_TRANSFER_DEPARTMENT = "complaint:transfer_department"

    EVIDENCE_UPLOAD = "evidence:upload"
    EVIDENCE_READ = "evidence:read"
    EVIDENCE_MANAGE_RETENTION = "evidence:manage_retention"

    SLA_READ = "sla:read"
    SLA_MANAGE = "sla:manage"
    SLA_RUN_ESCALATION = "sla:run_escalation"

    GIS_READ = "gis:read"
    GIS_MANAGE = "gis:manage"

    ANALYTICS_READ = "analytics:read"
    ANALYTICS_EXPORT = "analytics:export"

    AUDIT_READ = "audit:read"
    AUDIT_VERIFY = "audit:verify"

    USER_READ_SCOPED = "user:read_scoped"
    USER_MANAGE = "user:manage"

    NOTIFICATION_READ = "notification:read"
    DEPARTMENT_MANAGE = "department:manage"


ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.CITIZEN: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.GIS_READ,
        Permission.NOTIFICATION_READ,
    },
    UserRole.GOVERNMENT_OFFICIAL: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.GIS_READ,
        Permission.NOTIFICATION_READ,
    },
    UserRole.SECRETARIAT_OFFICER: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ASSIGN,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.GIS_READ,
        Permission.ANALYTICS_READ,
        Permission.NOTIFICATION_READ,
    },
    UserRole.DEPARTMENT_OFFICER: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.GIS_READ,
        Permission.ANALYTICS_READ,
        Permission.NOTIFICATION_READ,
    },
    UserRole.DEPARTMENT_HEAD: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_ASSIGN,
        Permission.COMPLAINT_REASSIGN,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.COMPLAINT_REVIEW_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.SLA_MANAGE,
        Permission.GIS_READ,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
        Permission.USER_READ_SCOPED,
        Permission.NOTIFICATION_READ,
    },
    UserRole.DISTRICT_COLLECTOR: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_ASSIGN,
        Permission.COMPLAINT_REASSIGN,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.COMPLAINT_REVIEW_APPEAL,
        Permission.COMPLAINT_TRANSFER_DEPARTMENT,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.SLA_MANAGE,
        Permission.SLA_RUN_ESCALATION,
        Permission.GIS_READ,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
        Permission.AUDIT_READ,
        Permission.USER_READ_SCOPED,
        Permission.USER_MANAGE,
        Permission.NOTIFICATION_READ,
    },
    UserRole.STATE_ADMIN: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_ASSIGN,
        Permission.COMPLAINT_REASSIGN,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.COMPLAINT_REVIEW_APPEAL,
        Permission.COMPLAINT_TRANSFER_DEPARTMENT,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.EVIDENCE_MANAGE_RETENTION,
        Permission.SLA_READ,
        Permission.SLA_MANAGE,
        Permission.SLA_RUN_ESCALATION,
        Permission.GIS_READ,
        Permission.GIS_MANAGE,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
        Permission.AUDIT_READ,
        Permission.AUDIT_VERIFY,
        Permission.USER_READ_SCOPED,
        Permission.USER_MANAGE,
        Permission.NOTIFICATION_READ,
        Permission.DEPARTMENT_MANAGE,
    },
    UserRole.STATE_NODAL_OFFICER: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_ASSIGN,
        Permission.COMPLAINT_REASSIGN,
        Permission.COMPLAINT_UPDATE_STATUS,
        Permission.COMPLAINT_ESCALATE,
        Permission.COMPLAINT_RESOLVE,
        Permission.COMPLAINT_APPEAL,
        Permission.COMPLAINT_REVIEW_APPEAL,
        Permission.COMPLAINT_TRANSFER_DEPARTMENT,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.EVIDENCE_MANAGE_RETENTION,
        Permission.SLA_READ,
        Permission.SLA_MANAGE,
        Permission.SLA_RUN_ESCALATION,
        Permission.GIS_READ,
        Permission.GIS_MANAGE,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
        Permission.AUDIT_READ,
        Permission.AUDIT_VERIFY,
        Permission.USER_READ_SCOPED,
        Permission.USER_MANAGE,
        Permission.NOTIFICATION_READ,
        Permission.DEPARTMENT_MANAGE,
    },
    UserRole.AUDITOR: {
        Permission.COMPLAINT_CREATE,
        Permission.COMPLAINT_READ_OWN,
        Permission.COMPLAINT_READ_SCOPED,
        Permission.COMPLAINT_APPEAL,
        Permission.EVIDENCE_UPLOAD,
        Permission.EVIDENCE_READ,
        Permission.SLA_READ,
        Permission.GIS_READ,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
        Permission.AUDIT_READ,
        Permission.AUDIT_VERIFY,
        Permission.USER_READ_SCOPED,
        Permission.NOTIFICATION_READ,
    },
    UserRole.SUPER_ADMIN: set(Permission),
}


def has_permission(role: UserRole | str, permission: Permission) -> bool:
    """Check if the given role grants the requested permission."""
    try:
        parsed = UserRole(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(parsed, set())


def get_govt_level(role: UserRole | str) -> GovernmentLevel:
    """Return the administrative government tier for a given role."""
    try:
        return ROLE_GOVT_LEVEL.get(UserRole(role), GovernmentLevel.CITIZEN)
    except ValueError:
        return GovernmentLevel.CITIZEN


def get_manageable_roles(actor_role: UserRole | str) -> list[str]:
    """Return sorted role names that the actor's government level is permitted to manage."""
    try:
        parsed = UserRole(actor_role)
    except ValueError:
        return []
    allowed = ROLE_MANAGEABLE_SUBORDINATE_ROLES.get(parsed, set())
    return sorted(r.value for r in allowed)


def can_manage_target_role(actor_role: UserRole | str, target_role: UserRole | str) -> bool:
    """Verify whether actor_role can provision or modify target_role without escalation."""
    try:
        a_role = UserRole(actor_role)
        t_role = UserRole(target_role)
    except ValueError:
        return False
    return t_role in ROLE_MANAGEABLE_SUBORDINATE_ROLES.get(a_role, set())
