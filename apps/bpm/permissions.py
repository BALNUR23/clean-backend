from rest_framework.permissions import BasePermission

from accounts.access_policy import AccessPolicy


class CanManageBpmTemplates(BasePermission):
    """Allow access to users who hold the bpm.manage_templates permission."""

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and AccessPolicy.can_manage_bpm_templates(request.user)
        )
