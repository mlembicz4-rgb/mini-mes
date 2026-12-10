from rest_framework.permissions import BasePermission


def require_roles(*allowed_roles):
    class RolePermission(BasePermission):
        message = f"Brak uprawnień. Wymagana jedna z ról: {', '.join(allowed_roles)}."

        def has_permission(self, request, view):
            user = request.user
            if not user or not getattr(user, "is_authenticated", False):
                return False
            return user.rola in allowed_roles

    return RolePermission
