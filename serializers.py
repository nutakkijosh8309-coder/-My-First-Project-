from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Payment, Policy, PolicyHolder, PremiumSchedule, Receipt, Reminder

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role", "password"]

    def create(self, validated):
        pw = validated.pop("password")
        user = User(**validated)
        user.set_password(pw)           # stored as hash
        user.save()
        return user


class PolicyHolderSerializer(serializers.ModelSerializer):
    class Meta:
        model = PolicyHolder
        fields = "__all__"


class PolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = Policy
        fields = "__all__"

    def validate_premium_amount(self, v):
        if v <= 0:
            raise serializers.ValidationError("Premium must be greater than zero.")
        return v


class ScheduleSerializer(serializers.ModelSerializer):
    policy_number = serializers.CharField(source="policy.policy_number", read_only=True)
    holder_name = serializers.CharField(source="policy.holder.name", read_only=True)
    paid_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = PremiumSchedule
        fields = ["id", "policy", "policy_number", "holder_name", "due_date",
                  "due_amount", "paid_amount", "balance", "status"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = "__all__"
        read_only_fields = ["status", "recorded_by"]

    def validate_amount_paid(self, v):
        if v <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        return v


class ReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = Receipt
        fields = "__all__"


class ReminderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reminder
        fields = "__all__"
