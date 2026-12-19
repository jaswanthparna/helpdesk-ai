from enum import StrEnum


class PermissionCode(StrEnum):
    POLICY_READ = "policy:read"

    PROFILE_READ_SELF = "profile:read:self"

    LEAVE_READ_SELF = "leave:read:self"
    LEAVE_READ_ANY = "leave:read:any"

    ASSET_READ_SELF = "asset:read:self"
    ASSET_MANAGE = "asset:manage"

    TICKET_CREATE_SELF = "ticket:create:self"
    TICKET_READ_SELF = "ticket:read:self"
    TICKET_MANAGE_IT = "ticket:manage:it"

    HR_RECORD_MANAGE = "hr:record:manage"


PERMISSION_DESCRIPTIONS = {
    PermissionCode.POLICY_READ:
        "Read company policies",

    PermissionCode.PROFILE_READ_SELF:
        "Read own employee profile",

    PermissionCode.LEAVE_READ_SELF:
        "Read own leave balance",

    PermissionCode.LEAVE_READ_ANY:
        "Read employee leave balances",

    PermissionCode.ASSET_READ_SELF:
        "Read own assigned IT assets",

    PermissionCode.ASSET_MANAGE:
        "Manage company IT assets",

    PermissionCode.TICKET_CREATE_SELF:
        "Create own support tickets",

    PermissionCode.TICKET_READ_SELF:
        "Read own support tickets",

    PermissionCode.TICKET_MANAGE_IT:
        "Manage IT support tickets",

    PermissionCode.HR_RECORD_MANAGE:
        "Manage authorized HR records",
}


BASE_EMPLOYEE_PERMISSIONS = frozenset({
    PermissionCode.POLICY_READ,
    PermissionCode.PROFILE_READ_SELF,
    PermissionCode.LEAVE_READ_SELF,
    PermissionCode.ASSET_READ_SELF,
    PermissionCode.TICKET_CREATE_SELF,
    PermissionCode.TICKET_READ_SELF,
})


ROLE_PERMISSIONS = {
    "employee": BASE_EMPLOYEE_PERMISSIONS,

    "hr_admin": BASE_EMPLOYEE_PERMISSIONS | {
        PermissionCode.LEAVE_READ_ANY,
        PermissionCode.HR_RECORD_MANAGE,
    },

    "it_support": BASE_EMPLOYEE_PERMISSIONS | {
        PermissionCode.TICKET_MANAGE_IT,
        PermissionCode.ASSET_MANAGE,
    },

    "developer": BASE_EMPLOYEE_PERMISSIONS,
}