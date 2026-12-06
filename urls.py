from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("users", views.UserViewSet)
router.register("policyholders", views.PolicyHolderViewSet)
router.register("policies", views.PolicyViewSet)
router.register("schedules", views.ScheduleViewSet)
router.register("payments", views.PaymentViewSet)
router.register("receipts", views.ReceiptViewSet)
router.register("reminders", views.ReminderViewSet)

urlpatterns = [
    path("auth/login/", views.LoginView.as_view()),
    path("reports/collection/", views.CollectionReport.as_view()),
    path("reports/outstanding/", views.OutstandingReport.as_view()),
    path("", include(router.urls)),
]
