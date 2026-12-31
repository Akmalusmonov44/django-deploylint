"""Intentionally insecure, synthetic settings for a scanner demonstration."""
import os

DEBUG = bool(os.getenv("DEBUG", "False"))
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "fake-demo-fallback-not-a-real-secret")
ALLOWED_HOSTS = ["example.org"] + ["*"]
DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql",
                         "HOST": os.getenv("DB_HOST"), "PASSWORD": "fake-demo-password"}}
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
