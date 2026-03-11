from django.contrib.sessions.models import Session
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access_policy import AccessPolicy
from accounts.models import PasswordResetToken, User, UserSession


def _ensure_admin_like(user):
    if not AccessPolicy.is_admin_like(user):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Only department head/admin/super admin can perform this action.")


class SecurityUnlockUsersAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _ensure_admin_like(request.user)
        user_ids = request.data.get("user_ids") or []
        reset_all = bool(request.data.get("all"))

        qs = User.objects.all()
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if request.user.department_id:
                qs = qs.filter(department_id=request.user.department_id)
            else:
                qs = qs.none()

        if not reset_all:
            if not isinstance(user_ids, list) or not user_ids:
                return Response({"detail": "Provide user_ids or set all=true."}, status=400)
            qs = qs.filter(id__in=user_ids)

        updated = qs.update(failed_login_attempts=0, lockout_until=None, is_blocked=False)
        return Response({"updated_users": int(updated)})


class SecurityForceLogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _ensure_admin_like(request.user)
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            return Response({"detail": "Only admin/superadmin can force logout all users."}, status=403)

        deleted_sessions, _ = Session.objects.all().delete()
        deleted_custom_sessions, _ = UserSession.objects.all().delete()
        deleted_tokens, _ = PasswordResetToken.objects.filter(is_used=False).delete()
        return Response(
            {
                "deleted_sessions": int(deleted_sessions),
                "deleted_custom_sessions": int(deleted_custom_sessions),
                "deleted_unused_reset_tokens": int(deleted_tokens),
            }
        )
