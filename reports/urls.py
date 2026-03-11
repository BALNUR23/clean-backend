from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    EmployeeDailyReportAPIView,
    OnboardingReportsAPIView,
    OnboardingReportDetailAPIView,
    OnboardingReportReviewAPIView,
    SubmitOnboardingReportView,
    AdminOnboardingReportViewSet,
    OnboardingReportLogViewSet,
    ReportNotificationViewSet,
)

router = DefaultRouter()
router.register(
    r"admin/onboarding/reports",
    AdminOnboardingReportViewSet,
    basename="admin-onboarding-reports",
)
router.register(
    r"admin/onboarding/report-logs",
    OnboardingReportLogViewSet,
    basename="admin-onboarding-report-logs",
)
router.register(
    r"notifications",
    ReportNotificationViewSet,
    basename="report-notifications",
)

urlpatterns = [
    path("onboarding/", OnboardingReportsAPIView.as_view(), name="onboarding-reports"),
    path("onboarding/<uuid:report_id>/", OnboardingReportDetailAPIView.as_view(), name="onboarding-report-detail"),
    path("onboarding/<uuid:report_id>/review/", OnboardingReportReviewAPIView.as_view(), name="onboarding-report-review"),
    path("submit/", SubmitOnboardingReportView.as_view(), name="submit-report"),
    path("employee/daily/", EmployeeDailyReportAPIView.as_view(), name="employee-daily-report"),
    path("", include(router.urls)),
]
