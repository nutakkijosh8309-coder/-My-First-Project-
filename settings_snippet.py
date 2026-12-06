# Add these to your Django project's settings.py
# (django-admin startproject config . && python manage.py startapp tracker)

INSTALLED_APPS += [
    "rest_framework",
    "rest_framework.authtoken",
    "tracker",
]

AUTH_USER_MODEL = "tracker.User"   # must be set BEFORE the first migrate

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
}

# MySQL (as per your project report). Remove to keep default SQLite.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": "premium_tracker",
        "USER": "root",
        "PASSWORD": "your_password",
        "HOST": "localhost",
        "PORT": "3306",
    }
}

# --- config/urls.py ---
# from django.urls import path, include
# urlpatterns = [path("admin/", admin.site.urls), path("api/", include("tracker.urls"))]
