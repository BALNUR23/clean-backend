from django.urls import path

from .views import TimeEntryDetailAPIView, TimeEntryMyAPIView, TimeEntryTeamAPIView


urlpatterns = [
    path("my/", TimeEntryMyAPIView.as_view(), name="tracking-my"),
    path("my/<int:pk>/", TimeEntryDetailAPIView.as_view(), name="tracking-detail"),
    path("team/", TimeEntryTeamAPIView.as_view(), name="tracking-team"),
]

