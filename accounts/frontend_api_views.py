from __future__ import annotations

from django.db.models import Q
from django.utils import timezone, translation
from rest_framework import serializers, status
from rest_framework.exceptions import ErrorDetail, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.i18n import request_language, role_label, tr

from .access_policy import AccessPolicy
from .models import DepartmentSubdivision, PromotionRequest, Role, User


def _department_head_role_name():
    return getattr(Role.Name, "DEPARTMENT_HEAD", "DEPARTMENT_HEAD")


def _role_to_front(role: Role | None) -> str:
    if not role:
        return ""
    mapping = {
        Role.Name.SUPER_ADMIN: "superadmin",
        Role.Name.ADMINISTRATOR: "administrator",
        Role.Name.ADMIN: "admin",
        Role.Name.TEAMLEAD: "projectmanager",
        Role.Name.EMPLOYEE: "employee",
        Role.Name.INTERN: "intern",
        _department_head_role_name(): "department_head",
    }
    return mapping.get(role.name, role.name.lower())


def _user_to_front_payload(user: User) -> dict:
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    role_front = _role_to_front(user.role)
    current_lang = translation.get_language() or "ru"
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": full_name,
        "role": role_front,
        "role_label": role_label(role_front, current_lang),
        "department": user.department_id,
        "department_name": user.department.name if user.department_id else "",
        "subdivision": user.subdivision_id,
        "subdivision_name": user.subdivision.name if user.subdivision_id else "",
        "position": user.position_id,
        "position_name": user.position.name if user.position_id else (user.custom_position or ""),
        "manager": user.manager_id,
        "manager_name": (
            f"{user.manager.first_name} {user.manager.last_name}".strip() or user.manager.username
            if user.manager_id
            else ""
        ),
        "phone": user.phone or "",
        "telegram": user.telegram or "",
        "photo": user.photo.url if getattr(user, "photo", None) else "",
        "hire_date": user.date_joined.date().isoformat() if user.date_joined else None,
        "is_active": user.is_active,
    }


def _ensure_admin_like(user: User):
    if not AccessPolicy.is_admin_like(user):
        raise PermissionDenied("Only department head/admin/super admin can perform this action.")


def _is_privileged_target(target: User) -> bool:
    if not getattr(target, "role_id", None):
        return False
    return target.role.name in {
        _department_head_role_name(),
        Role.Name.ADMINISTRATOR,
        Role.Name.ADMIN,
        Role.Name.SUPER_ADMIN,
    }


def _resolve_role(value: str | None) -> Role | None:
    if not value:
        return None
    normalized = str(value).strip().upper()
    aliases = {
        "PROJECTMANAGER": Role.Name.TEAMLEAD,
        "PROJECT_MANAGER": Role.Name.TEAMLEAD,
        "TEAMLEAD": Role.Name.TEAMLEAD,
        "TEAM_LEAD": Role.Name.TEAMLEAD,
        "DEPARTMENTHEAD": Role.Name.ADMINISTRATOR,
        "DEPARTMENT_HEAD": Role.Name.ADMINISTRATOR,
        "ADMINISTRATOR": Role.Name.ADMINISTRATOR,
        "ADMIN": Role.Name.ADMIN,
        "SUPERADMIN": Role.Name.SUPER_ADMIN,
        "SUPER_ADMIN": Role.Name.SUPER_ADMIN,
        "EMPLOYEE": Role.Name.EMPLOYEE,
        "INTERN": Role.Name.INTERN,
    }
    role_name = aliases.get(normalized)
    if not role_name:
        return None
    return Role.objects.filter(name=role_name).first()


class FrontendUsersSerializer(serializers.ModelSerializer):
    role = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(required=False, allow_blank=False, write_only=True)

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "department",
            "subdivision",
            "position",
            "manager",
            "custom_position",
            "telegram",
            "phone",
            "is_active",
            "role",
            "password",
        )

    def validate_role(self, value):
        if not value:
            return value
        role = _resolve_role(value)
        if not role:
            raise serializers.ValidationError("Unknown role.")
        return role.name


class FrontendUsersCollectionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = User.objects.select_related("role", "department", "position", "manager").order_by("id")
        if AccessPolicy.is_admin_like(request.user):
            if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
                qs = qs.filter(
                    Q(role__name=Role.Name.INTERN)
                    | Q(role__name=Role.Name.EMPLOYEE, department_id=request.user.department_id)
                    | Q(role__name=Role.Name.TEAMLEAD, department_id=request.user.department_id)
                )
        else:
            qs = qs.filter(is_active=True).exclude(role__name=Role.Name.SUPER_ADMIN)
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )
        return Response([_user_to_front_payload(item) for item in qs])

    def post(self, request):
        _ensure_admin_like(request.user)
        serializer = FrontendUsersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = dict(serializer.validated_data)
        password = validated.pop("password", None)
        role_name = validated.pop("role", None)

        user = User(**validated)
        user.role = _resolve_role(role_name) or Role.objects.filter(name=Role.Name.INTERN).first()
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if user.role and user.role.name in {Role.Name.EMPLOYEE, Role.Name.TEAMLEAD}:
                if not request.user.department_id:
                    return Response({"detail": "Department head must belong to a department."}, status=400)
                user.department_id = request.user.department_id
            elif user.role and user.role.name == Role.Name.INTERN:
                user.department = None

        if user.role and user.role.name == Role.Name.TEAMLEAD and user.manager_id:
            return Response({"detail": "Teamlead cannot have a manager."}, status=400)
        if user.manager_id:
            manager = User.objects.select_related("role").filter(id=user.manager_id).first()
            if not manager or manager.role.name != Role.Name.TEAMLEAD:
                return Response({"detail": "Manager must be a teamlead."}, status=400)
            if (
                AccessPolicy.is_admin(request.user)
                and request.user.department_id
                and manager.department_id != request.user.department_id
            ):
                return Response({"detail": "Department head can assign only teamleads from own department."}, status=403)
        if user.subdivision_id:
            subdivision = DepartmentSubdivision.objects.filter(id=user.subdivision_id, is_active=True).first()
            if not subdivision:
                return Response({"detail": "Subdivision not found."}, status=400)
            if user.department_id and subdivision.department_id != user.department_id:
                return Response({"detail": "Subdivision must belong to selected department."}, status=400)
            if not user.department_id:
                user.department_id = subdivision.department_id
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if user.role and user.role.name in {
                _department_head_role_name(),
                Role.Name.ADMINISTRATOR,
                Role.Name.ADMIN,
                Role.Name.SUPER_ADMIN,
            }:
                return Response({"detail": "Department head cannot create privileged users."}, status=403)
        if not user.role:
            return Response({"detail": "Default role INTERN not found. Run role seed first."}, status=400)
        user.set_password(password or "ChangeMe123!")
        user.save()
        return Response(_user_to_front_payload(user), status=status.HTTP_201_CREATED)


class FrontendUsersDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_user(self, user_id: int) -> User:
        user = User.objects.select_related("role", "department", "position", "manager").filter(id=user_id).first()
        if not user:
            lang = request_language(getattr(self, "request", None))
            raise NotFound(ErrorDetail(tr("user_not_found", lang), code="user_not_found"))
        return user

    def patch(self, request, user_id: int):
        _ensure_admin_like(request.user)
        target = self._get_user(user_id)
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if _is_privileged_target(target):
                return Response({"detail": "Department head cannot edit privileged users."}, status=403)
        serializer = FrontendUsersSerializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        validated = dict(serializer.validated_data)
        role_name = validated.pop("role", None)
        password = validated.pop("password", None)
        next_role = _resolve_role(role_name) if role_name else target.role
        if role_name and AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if next_role and next_role.name in {
                _department_head_role_name(),
                Role.Name.ADMINISTRATOR,
                Role.Name.ADMIN,
                Role.Name.SUPER_ADMIN,
            }:
                return Response({"detail": "Department head cannot assign privileged role."}, status=403)

        if next_role and next_role.name == Role.Name.TEAMLEAD:
            if "manager" in validated and validated.get("manager"):
                return Response({"detail": "Teamlead cannot have a manager."}, status=400)
            validated["manager"] = None
        if "manager" in validated:
            manager = validated.get("manager")
            if manager:
                manager = User.objects.select_related("role").filter(id=manager.id).first()
                if not manager or manager.role.name != Role.Name.TEAMLEAD:
                    return Response({"detail": "Manager must be a teamlead."}, status=400)
                if (
                    AccessPolicy.is_admin(request.user)
                    and request.user.department_id
                    and manager.department_id != request.user.department_id
                ):
                    return Response({"detail": "Department head can assign only teamleads from own department."}, status=403)
        next_department = validated.get("department", target.department)
        next_subdivision = validated.get("subdivision", target.subdivision)
        if next_subdivision:
            subdivision = DepartmentSubdivision.objects.filter(id=next_subdivision.id, is_active=True).first()
            if not subdivision:
                return Response({"detail": "Subdivision not found."}, status=400)
            if next_department and subdivision.department_id != next_department.id:
                return Response({"detail": "Subdivision must belong to selected department."}, status=400)
            if not next_department:
                validated["department"] = subdivision.department
        for field, value in validated.items():
            setattr(target, field, value)
        if role_name:
            target.role = next_role
            if next_role and next_role.name == Role.Name.TEAMLEAD:
                target.manager = None
        if password:
            target.set_password(password)
        target.save()
        return Response(_user_to_front_payload(target))

    def delete(self, request, user_id: int):
        _ensure_admin_like(request.user)
        target = self._get_user(user_id)
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if _is_privileged_target(target):
                return Response({"detail": "Department head cannot delete privileged users."}, status=403)
        target.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FrontendUsersToggleStatusAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id: int):
        _ensure_admin_like(request.user)
        target = User.objects.filter(id=user_id).first()
        if not target:
            lang = request_language(request)
            raise NotFound(ErrorDetail(tr("user_not_found", lang), code="user_not_found"))
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if _is_privileged_target(target):
                return Response({"detail": "Department head cannot change status of privileged users."}, status=403)
        target.is_active = not target.is_active
        target.is_blocked = not target.is_active
        target.save(update_fields=["is_active", "is_blocked"])
        target.refresh_from_db()
        return Response(_user_to_front_payload(target))


class FrontendUsersSetRoleAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, user_id: int):
        _ensure_admin_like(request.user)
        target = User.objects.filter(id=user_id).first()
        if not target:
            lang = request_language(request)
            raise NotFound(ErrorDetail(tr("user_not_found", lang), code="user_not_found"))
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if _is_privileged_target(target):
                return Response({"detail": "Department head cannot change role of privileged users."}, status=403)
        role = _resolve_role(request.data.get("role"))
        if not role:
            lang = request_language(request)
            return Response({"code": "invalid_role", "detail": tr("invalid_role", lang)}, status=400)
        if AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if role.name in {
                _department_head_role_name(),
                Role.Name.ADMINISTRATOR,
                Role.Name.ADMIN,
                Role.Name.SUPER_ADMIN,
            }:
                return Response({"detail": "Department head cannot assign privileged role."}, status=403)
        target.role = role
        if role.name == Role.Name.TEAMLEAD:
            target.manager = None
            target.save(update_fields=["role", "manager"])
        else:
            target.save(update_fields=["role"])
        target.refresh_from_db()
        return Response(_user_to_front_payload(target))


class FrontendPromotionRequestsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not AccessPolicy.is_admin_like(request.user):
            return Response([])
        qs = PromotionRequest.objects.select_related("user", "requested_role", "reviewed_by").order_by("-created_at")
        status_value = (request.query_params.get("status") or "").strip().lower()
        if status_value in {
            PromotionRequest.Status.PENDING,
            PromotionRequest.Status.APPROVED,
            PromotionRequest.Status.REJECTED,
        }:
            qs = qs.filter(status=status_value)
        return Response(
            [
                {
                    "id": item.id,
                    "user_id": item.user_id,
                    "username": item.user.username,
                    "requested_role": _role_to_front(item.requested_role),
                    "reason": item.reason,
                    "status": item.status,
                    "review_comment": item.review_comment,
                    "reviewed_by": item.reviewed_by.username if item.reviewed_by_id else None,
                    "reviewed_at": item.reviewed_at,
                    "created_at": item.created_at,
                }
                for item in qs
            ]
        )

    def post(self, request):
        role = _resolve_role(request.data.get("role") or request.data.get("requested_role"))
        if not role:
            return Response({"detail": "Invalid requested role."}, status=400)
        target_user = request.user
        requested_user_id = request.data.get("user_id")
        if requested_user_id:
            _ensure_admin_like(request.user)
            candidate = User.objects.filter(id=requested_user_id).first()
            if not candidate:
                return Response({"detail": "Target user not found."}, status=404)
            target_user = candidate
        reason = (request.data.get("reason") or "").strip()
        item = PromotionRequest.objects.create(user=target_user, requested_role=role, reason=reason)
        return Response(
            {
                "id": item.id,
                "user_id": item.user_id,
                "requested_role": _role_to_front(item.requested_role),
                "reason": item.reason,
                "status": item.status,
                "created_at": item.created_at,
            },
            status=201,
        )


class FrontendPromotionRequestsActionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id: int, action: str):
        _ensure_admin_like(request.user)
        item = PromotionRequest.objects.select_related("user", "requested_role").filter(id=request_id).first()
        if not item:
            raise NotFound("Promotion request not found.")
        if item.status != PromotionRequest.Status.PENDING:
            return Response({"detail": "Request already processed."}, status=400)

        action_value = (action or "").strip().lower()
        comment = (request.data.get("comment") or request.data.get("reason") or "").strip()
        if action_value == "approve":
            item.status = PromotionRequest.Status.APPROVED
            target_user = item.user
            target_user.role = item.requested_role
            update_fields = ["role"]

            if target_user.subdivision_id and item.requested_role.name in {Role.Name.EMPLOYEE, Role.Name.TEAMLEAD}:
                subdivision = DepartmentSubdivision.objects.select_related("department").filter(
                    id=target_user.subdivision_id,
                    is_active=True,
                ).first()
                if subdivision:
                    if target_user.department_id != subdivision.department_id:
                        target_user.department_id = subdivision.department_id
                        update_fields.append("department")
                else:
                    target_user.subdivision = None
                    update_fields.append("subdivision")

            target_user.save(update_fields=update_fields)
        elif action_value == "reject":
            item.status = PromotionRequest.Status.REJECTED
        else:
            return Response({"detail": "Unknown action."}, status=400)

        item.review_comment = comment
        item.reviewed_by = request.user
        item.reviewed_at = timezone.now()
        item.save(update_fields=["status", "review_comment", "reviewed_by", "reviewed_at", "updated_at"])
        return Response(
            {
                "id": item.id,
                "status": item.status,
                "review_comment": item.review_comment,
                "reviewed_at": item.reviewed_at,
            }
        )
