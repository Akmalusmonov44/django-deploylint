# Intentionally unsafe demonstration; never use these settings in production.
DEBUG = True
SECRET_KEY = "not-a-real-secret-demo"
ALLOWED_HOSTS = ["*"]
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
MIDDLEWARE = []
