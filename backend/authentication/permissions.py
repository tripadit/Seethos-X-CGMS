from rest_framework import permissions

class IsSuperAdminUser(permissions.BasePermission):
    """Allows access only to Super Admin users."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.is_super_admin()
        )

IsSuperAdmin = IsSuperAdminUser


class IsDepartmentHeadUser(permissions.BasePermission):
    """Allows access only to Department Head users."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.is_dept_head()
        )


class IsStaffOrAdmin(permissions.BasePermission):
    """Allows access to either Department Head or Super Admin."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            (request.user.is_super_admin() or request.user.is_dept_head())
        )


class IsCitizenUser(permissions.BasePermission):
    """Allows access only to citizen users."""
    def has_permission(self, request, view):
        return bool(
            request.user and
            request.user.is_authenticated and
            request.user.is_citizen_user()
        )
