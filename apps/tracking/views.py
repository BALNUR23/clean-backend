from django.db.models import Sum
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access_policy import AccessPolicy
from accounts.models import User

from .models import TimeEntry
from .serializers import TimeEntryCreateSerializer, TimeEntrySerializer


class TimeEntryMyAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = TimeEntry.objects.filter(user=request.user)
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            qs = qs.filter(work_date__gte=date_from)
        if date_to:
            qs = qs.filter(work_date__lte=date_to)
        items = list(qs.order_by("-work_date", "-created_at", "-id"))
        total_seconds = qs.aggregate(total=Sum("duration_seconds")).get("total") or 0
        return Response({
            "results": TimeEntrySerializer(items, many=True).data,
            "summary": {
                "total_seconds": total_seconds,
                "count": len(items),
            },
        })

    def post(self, request):
        serializer = TimeEntryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = serializer.save(user=request.user)
        return Response(TimeEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class TimeEntryDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        try:
            entry = TimeEntry.objects.get(pk=pk)
        except TimeEntry.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        if entry.user_id != request.user.id and not AccessPolicy.is_admin_like(request.user):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)

        entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimeEntryTeamAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not (AccessPolicy.is_admin_like(request.user) or AccessPolicy.is_teamlead(request.user)):
            return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)

        users = User.objects.filter(is_active=True)
        if AccessPolicy.is_teamlead(request.user):
            users = users.filter(manager_id=request.user.id)
        elif AccessPolicy.is_admin(request.user) and not AccessPolicy.is_super_admin(request.user):
            if request.user.department_id:
                users = users.filter(department_id=request.user.department_id)
            else:
                users = users.none()

        qs = TimeEntry.objects.filter(user__in=users).select_related("user")
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if date_from:
            qs = qs.filter(work_date__gte=date_from)
        if date_to:
            qs = qs.filter(work_date__lte=date_to)
        return Response(TimeEntrySerializer(qs.order_by("-work_date", "-created_at", "-id")[:200], many=True).data)

