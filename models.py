import calendar
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Sum


def add_months(d, months):
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day)


class User(AbstractUser):                       # USER table
    ROLES = [
        ("POLICYHOLDER", "Policyholder"),
        ("AGENT", "Insurance Agent"),
        ("ACCOUNTS", "Accounts Staff"),
        ("MANAGER", "Manager"),
        ("ADMIN", "Administrator"),
    ]
    role = models.CharField(max_length=15, choices=ROLES, default="POLICYHOLDER")


class PolicyHolder(models.Model):               # POLICYHOLDER table
    user = models.OneToOneField(User, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="holder")
    agent = models.ForeignKey(User, null=True, blank=True,
                              on_delete=models.SET_NULL, related_name="assigned_holders")
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    email = models.EmailField()
    address = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Policy(models.Model):                     # POLICY table
    FREQ_MONTHS = {"MONTHLY": 1, "QUARTERLY": 3, "HALF_YEARLY": 6, "ANNUAL": 12}
    FREQUENCIES = [(k, k.title().replace("_", " ")) for k in FREQ_MONTHS]
    STATUSES = [("ACTIVE", "Active"), ("LAPSED", "Lapsed"), ("CLOSED", "Closed")]

    policy_number = models.CharField(max_length=30, unique=True)
    holder = models.ForeignKey(PolicyHolder, on_delete=models.CASCADE, related_name="policies")
    policy_type = models.CharField(max_length=50)
    start_date = models.DateField()
    term_years = models.PositiveIntegerField(default=1)
    premium_amount = models.DecimalField(max_digits=12, decimal_places=2)  # per installment
    frequency = models.CharField(max_length=12, choices=FREQUENCIES)
    status = models.CharField(max_length=10, choices=STATUSES, default="ACTIVE")

    def generate_schedule(self):
        step = self.FREQ_MONTHS[self.frequency]
        for i in range((12 // step) * self.term_years):
            PremiumSchedule.objects.create(
                policy=self,
                due_date=add_months(self.start_date, step * i),
                due_amount=self.premium_amount,
            )

    def __str__(self):
        return self.policy_number


class PremiumSchedule(models.Model):            # PREMIUM_SCHEDULE table
    STATUSES = [("PENDING", "Pending"), ("PARTIAL", "Partially Paid"),
                ("PAID", "Paid"), ("OVERDUE", "Overdue")]

    policy = models.ForeignKey(Policy, on_delete=models.CASCADE, related_name="schedules")
    due_date = models.DateField()
    due_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUSES, default="PENDING")

    class Meta:
        ordering = ["due_date"]

    @property
    def paid_amount(self):
        return self.payments.filter(status="SUCCESS").aggregate(
            s=Sum("amount_paid"))["s"] or Decimal("0")

    @property
    def balance(self):
        return self.due_amount - self.paid_amount

    def refresh_status(self):
        paid = self.paid_amount
        if paid >= self.due_amount:
            self.status = "PAID"
        elif self.due_date < date.today():
            self.status = "OVERDUE"
        elif paid > 0:
            self.status = "PARTIAL"
        else:
            self.status = "PENDING"
        self.save(update_fields=["status"])

    @classmethod
    def mark_overdue(cls):
        cls.objects.filter(status__in=["PENDING", "PARTIAL"],
                           due_date__lt=date.today()).update(status="OVERDUE")


class Payment(models.Model):                    # PAYMENT table
    MODES = [("ONLINE", "Online Transfer"), ("UPI", "UPI"), ("CARD", "Card"),
             ("CASH", "Cash"), ("CHEQUE", "Cheque")]
    STATUSES = [("PENDING", "Pending"), ("SUCCESS", "Success"), ("FAILED", "Failed")]

    schedule = models.ForeignKey(PremiumSchedule, on_delete=models.CASCADE, related_name="payments")
    payment_date = models.DateField()
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2)
    mode = models.CharField(max_length=10, choices=MODES)
    transaction_reference = models.CharField(max_length=50, unique=True)  # blocks duplicates
    status = models.CharField(max_length=10, choices=STATUSES, default="PENDING")
    recorded_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)


class Receipt(models.Model):                    # RECEIPT table
    payment = models.OneToOneField(Payment, on_delete=models.CASCADE, related_name="receipt")
    receipt_date = models.DateField(auto_now_add=True)
    receipt_number = models.CharField(max_length=30, unique=True)


class Reminder(models.Model):                   # REMINDER table
    TYPES = [("BEFORE_DUE", "Before Due"), ("OVERDUE", "Overdue")]
    schedule = models.ForeignKey(PremiumSchedule, on_delete=models.CASCADE, related_name="reminders")
    reminder_date = models.DateField()
    type = models.CharField(max_length=12, choices=TYPES)
    delivery_status = models.CharField(max_length=10, default="PENDING")  # PENDING/SENT/FAILED
