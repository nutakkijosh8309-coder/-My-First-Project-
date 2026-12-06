from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.db.models import Count, Sum
from django.utils.dateparse import parse_date
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Payment, Policy, PolicyHolder, PremiumSchedule, Receipt, Reminder
from .serializers import (PaymentSerializer, PolicyHolderSerializer, PolicySerializer,
                          ReceiptSerializer, ReminderSerializer, ScheduleSerializer,
                          UserSerializer)

User = get_user_model()
STAFF = ("AGENT", "ACCOUNTS", "MANAGER", "ADMIN")


# ---------- permissions & scoping ----------
class ReadAnyWriteStaff(BasePermission):
    """Any logged-in user may read; only staff may write."""
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.method in SAFE_METHODS or request.user.role in STAFF


class RolePermission(BasePermission):
    roles = ()
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in self.roles


class AdminOnly(RolePermission):
    roles = ("ADMIN",)


class ReportAccess(RolePermission):
    roles = ("ACCOUNTS", "MANAGER", "ADMIN")


class ScopedMixin:
    """Policyholders see only their data; agents only their assigned holders' data."""
    scope_prefix = ""

    def get_queryset(self):
        qs = super().get_queryset()
        u = self.request.user
        if u.role == "POLICYHOLDER":
            return qs.filter(**{self.scope_prefix + "user": u})
        if u.role == "AGENT":
            return qs.filter(**{self.scope_prefix + "agent": u})
        return qs


# ---------- auth ----------
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        user = authenticate(username=request.data.get("username"),
                            password=request.data.get("password"))
        if not user:
            return Response({"detail": "Invalid username or password."}, status=400)  # TC02
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "role": user.role, "user_id": user.id})


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [AdminOnly]
    search_fields = ["username", "email", "role"]


# ---------- core resources ----------
class PolicyHolderViewSet(ScopedMixin, viewsets.ModelViewSet):
    queryset = PolicyHolder.objects.all().order_by("id")
    serializer_class = PolicyHolderSerializer
    permission_classes = [ReadAnyWriteStaff]
    search_fields = ["name", "phone", "email"]

    def perform_create(self, serializer):
        if PolicyHolder.objects.filter(
                email=serializer.validated_data["email"],
                phone=serializer.validated_data["phone"]).exists():
            raise ValidationError("Duplicate policyholder record.")
        serializer.save()


class PolicyViewSet(ScopedMixin, viewsets.ModelViewSet):
    queryset = Policy.objects.select_related("holder").order_by("id")
    serializer_class = PolicySerializer
    permission_classes = [ReadAnyWriteStaff]
    scope_prefix = "holder__"
    search_fields = ["policy_number", "holder__name", "policy_type"]

    @transaction.atomic
    def perform_create(self, serializer):
        policy = serializer.save()
        policy.generate_schedule()                   # due dates from frequency

    @action(detail=True, methods=["get"])
    def schedule(self, request, pk=None):
        PremiumSchedule.mark_overdue()
        qs = self.get_object().schedules.all()
        return Response(ScheduleSerializer(qs, many=True).data)


class ScheduleViewSet(ScopedMixin, viewsets.ReadOnlyModelViewSet):
    queryset = PremiumSchedule.objects.select_related("policy__holder")
    serializer_class = ScheduleSerializer
    scope_prefix = "policy__holder__"
    filterset_fields = ["status"]

    def get_queryset(self):
        PremiumSchedule.mark_overdue()
        qs = super().get_queryset()
        status_ = self.request.query_params.get("status")
        return qs.filter(status=status_.upper()) if status_ else qs

    @action(detail=False, methods=["get"])
    def upcoming(self, request):
        days = int(request.query_params.get("days", 30))
        qs = self.get_queryset().filter(
            status__in=["PENDING", "PARTIAL"],
            due_date__range=(date.today(), date.today() + timedelta(days=days)))
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=["get"])
    def overdue(self, request):
        qs = self.get_queryset().filter(status="OVERDUE")
        return Response(self.get_serializer(qs, many=True).data)


class PaymentViewSet(ScopedMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                     mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Payment.objects.select_related("schedule__policy__holder").order_by("-id")
    serializer_class = PaymentSerializer
    scope_prefix = "schedule__policy__holder__"
    search_fields = ["transaction_reference", "schedule__policy__policy_number"]

    def perform_create(self, serializer):
        u = self.request.user
        sched = serializer.validated_data["schedule"]
        if u.role == "AGENT":
            raise PermissionDenied("Agents cannot record payments.")
        if u.role == "POLICYHOLDER" and sched.policy.holder.user_id != u.id:
            raise PermissionDenied("This is not your policy.")
        if serializer.validated_data["amount_paid"] > sched.balance:
            raise ValidationError("Amount exceeds the outstanding balance.")
        serializer.save(status="PENDING", recorded_by=u)   # verified separately

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        if request.user.role not in ("ACCOUNTS", "ADMIN"):
            raise PermissionDenied("Only accounts staff can verify payments.")
        with transaction.atomic():
            p = self.get_object()
            if p.status == "SUCCESS":
                raise ValidationError("Payment already verified.")
            p.status = "SUCCESS"
            p.save(update_fields=["status"])
            p.schedule.refresh_status()
            receipt, _ = Receipt.objects.get_or_create(
                payment=p,
                defaults={"receipt_number": f"RCP-{date.today().year}-{p.id:05d}"})
        return Response({"payment": PaymentSerializer(p).data,
                         "receipt": ReceiptSerializer(receipt).data})

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if request.user.role not in ("ACCOUNTS", "ADMIN"):
            raise PermissionDenied("Only accounts staff can reject payments.")
        p = self.get_object()
        p.status = "FAILED"
        p.save(update_fields=["status"])
        return Response(PaymentSerializer(p).data)


class ReceiptViewSet(ScopedMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Receipt.objects.select_related("payment__schedule__policy__holder")
    serializer_class = ReceiptSerializer
    scope_prefix = "payment__schedule__policy__holder__"


class ReminderViewSet(ScopedMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Reminder.objects.select_related("schedule__policy__holder").order_by("-id")
    serializer_class = ReminderSerializer
    scope_prefix = "schedule__policy__holder__"

    @action(detail=False, methods=["post"])
    def generate(self, request):
        """Create reminders for dues in the next 7 days and for overdue dues."""
        if request.user.role not in STAFF:
            raise PermissionDenied()
        PremiumSchedule.mark_overdue()
        today, created = date.today(), 0
        due_soon = PremiumSchedule.objects.filter(
            status__in=["PENDING", "PARTIAL"],
            due_date__range=(today, today + timedelta(days=7)))
        overdue = PremiumSchedule.objects.filter(status="OVERDUE")
        for qs, kind in ((due_soon, "BEFORE_DUE"), (overdue, "OVERDUE")):
            for s in qs:
                _, new = Reminder.objects.get_or_create(
                    schedule=s, reminder_date=today, type=kind)
                created += new
        return Response({"reminders_created": created}, status=status.HTTP_201_CREATED)


# ---------- reports ----------
class CollectionReport(APIView):
    """GET /api/reports/collection/?from=2026-12-01&to=2026-12-31"""
    permission_classes = [ReportAccess]

    def get(self, request):
        start = parse_date(request.query_params.get("from", ""))
        end = parse_date(request.query_params.get("to", ""))
        if not start or not end:
            raise ValidationError("Provide 'from' and 'to' as YYYY-MM-DD.")
        qs = Payment.objects.filter(status="SUCCESS", payment_date__range=(start, end))
        total = qs.aggregate(total=Sum("amount_paid"), count=Count("id"))
        by_mode = qs.values("mode").annotate(total=Sum("amount_paid"), count=Count("id"))
        return Response({"from": start, "to": end,
                         "total_collected": total["total"] or 0,
                         "payments": total["count"], "by_mode": list(by_mode)})


class OutstandingReport(APIView):
    """GET /api/reports/outstanding/"""
    permission_classes = [ReportAccess]

    def get(self, request):
        PremiumSchedule.mark_overdue()
        rows, total = [], Decimal("0")
        for s in PremiumSchedule.objects.exclude(status="PAID").select_related("policy__holder"):
            bal = s.balance
            total += bal
            rows.append({"policy_number": s.policy.policy_number,
                         "policyholder": s.policy.holder.name,
                         "due_date": s.due_date, "balance": bal, "status": s.status})
        return Response({"total_outstanding": total, "count": len(rows), "items": rows})
