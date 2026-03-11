from django.urls import path

from .api_views import SecurityForceLogoutAPIView, SecurityUnlockUsersAPIView

urlpatterns = [
    path("unlock-users/", SecurityUnlockUsersAPIView.as_view(), name="security-unlock-users"),
    path("force-logout/", SecurityForceLogoutAPIView.as_view(), name="security-force-logout"),
]
