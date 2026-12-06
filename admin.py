from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Payment, Policy, PolicyHolder, PremiumSchedule, Receipt, Reminder, User

admin.site.register(User, UserAdmin)
for m in (PolicyHolder, Policy, PremiumSchedule, Payment, Receipt, Reminder):
    admin.site.register(m)
